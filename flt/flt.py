#!/usr/bin/env python3
"""
    Contents: "FLT" Python source code (c) 2023
  Repository: https://github.com/Russell-S-Harper/FLT
     Contact: russell.s.harper@gmail.com
"""
# Usage: python3 flt.py [-d] [-i input-file] [-o output-file] [-x extra-gcc-options]
#
# A translation of flt.php that produces the same output. To match PHP, which works on bytes, all text
# is handled as Latin-1 (one character per byte) and all regular expressions use re.ASCII. Helpers named
# php_* reproduce the PHP functions whose behaviour differs from the nearest Python equivalent.

import datetime
import glob
import json
import os
import re
import struct
import subprocess
import sys

FLT_VERSION = '1.0'	# Initial release

FLT_TYPE_REGEX = 'FLT'

INT_TYPE_REGEX = r'(?:(?:unsigned|signed|char|short|int|long|size_t|u?int[0-9]+_t)\s*)+'

# Marks an integer cast kept in front of its conversion from FLT, removed in postprocess
CAST_MARKER = '/*FLT_CAST*/'

FLT_LITERAL_REGEX = (
	r'\b[0-9]+\.[0-9]+[Ee][-+]?[0-9]+[FfLl]?'
	r'|\b[0-9]+\.[Ee][-+]?[0-9]+[FfLl]?'
	r'|\b\.[0-9]+[Ee][-+]?[0-9]+[FfLl]?'
	r'|\b[0-9]+[Ee][-+]?[0-9]+[FfLl]?'
	r'|\b[0-9]+\.[0-9]+[FfLl]?'
	r'|\b\.[0-9]+[FfLl]?'
	r'|\b[0-9]+\.[FfLl]?'
	r'|\b[0-9]+[Ff]')

# Like PHP's getrandmax()
GETRANDMAX = 2147483647

EOL = '\n'


# --- Byte-oriented text, matching PHP strings ---

def B(text):
	"""Converts UTF-8 text in this script (e.g. gcc's ‘ ’ quotes) to the Latin-1 form used for all data."""
	return text.encode('utf-8').decode('latin-1')


def read_file(name):
	if name is None:
		return sys.stdin.buffer.read().decode('latin-1')
	with open(name, 'rb') as f:
		return f.read().decode('latin-1')


def write_file(name, text):
	if name is None:
		sys.stdout.buffer.write(text.encode('latin-1'))
		sys.stdout.buffer.flush()
	else:
		with open(name, 'wb') as f:
			f.write(text.encode('latin-1'))


def stderr(text):
	sys.stderr.buffer.write(text.encode('latin-1'))
	sys.stderr.buffer.flush()


def stdout(text):
	sys.stdout.buffer.write(text.encode('latin-1'))
	sys.stdout.buffer.flush()


def shell_exec(command):
	"""Like PHP's shell_exec(): runs the command with /bin/sh and returns its output, or None if there is none."""
	output = subprocess.run(command, shell=True, stdout=subprocess.PIPE).stdout
	return output.decode('latin-1') if output else None


def match(pattern, subject):
	return re.search(pattern, subject, re.ASCII) is not None


def replace(pattern, replacement, subject, count=0):
	return re.sub(pattern, replacement, subject, count=count, flags=re.ASCII)


# --- PHP functions whose Python equivalents differ ---

def php_trim(s):
	# PHP's default trim() characters; Python's strip() would also remove \f, \x1c-\x1f, \x85, \xa0, etc.
	return s.strip(' \t\n\r\0\x0b')


def php_substr(s, start, length=None):
	n = len(s)
	if start > n:
		return ''
	if start < 0:
		start = max(n + start, 0)
	if length is None:
		return s[start:]
	if length < 0:
		end = n + length
		return s[start:end] if end > start else ''
	return s[start:start + length]


def php_rtrim(s):
	return s.rstrip(' \t\n\r\0\x0b')


def php_char(s, i):
	# Out-of-range string offsets read as '' in PHP 8 (with a warning)
	return s[i] if 0 <= i < len(s) else ''


def php_explode(separator, s, limit=None):
	return s.split(separator) if limit is None else s.split(separator, limit - 1)


_NUMERIC_PREFIX = re.compile(r'[ \t\n\r\x0b\f]*([+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)', re.ASCII)
_NUMERIC = re.compile(r'[ \t\n\r\x0b\f]*[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?[ \t\n\r\x0b\f]*\Z', re.ASCII)


def php_floatval(value):
	if value is None or value is False:
		return 0.0
	if value is True:
		return 1.0
	if isinstance(value, (int, float)):
		return float(value)
	m = _NUMERIC_PREFIX.match(value)
	return float(m.group(1)) if m else 0.0


def php_intval(value):
	# A leading number, which may have a fraction or exponent, truncated and capped to the 64-bit range
	m = _NUMERIC_PREFIX.match(value)
	if not m:
		return 0
	text = m.group(1)
	if re.fullmatch(r'[+-]?[0-9]+', text):
		number = int(text)
	else:
		x = float(text)
		if x != x:
			return 0
		number = int(x) if abs(x) < 2.0**63 else (2**63 - 1 if x > 0 else -2**63)
	return max(-2**63, min(2**63 - 1, number))


def php_is_numeric(value):
	if isinstance(value, bool) or value is None:
		return False
	if isinstance(value, (int, float)):
		return True
	return _NUMERIC.match(value) is not None


def php_pack_g_hex(value):
	"""Like strtoupper(bin2hex(pack('G', $value))): big-endian single precision, overflowing to infinity."""
	x = php_floatval(value)
	try:
		packed = struct.pack('>f', x)
	except OverflowError:
		packed = struct.pack('>f', float('inf') if x > 0 else float('-inf'))
	return packed.hex().upper()


def php_sprintf_g(value):
	"""Like PHP's sprintf('%g', $value), which differs from C, e.g. 1e+20 is printed as 1.0e+20."""
	x = php_floatval(value)
	if x != x:
		return 'NaN'
	if x in (float('inf'), float('-inf')):
		return '-INF' if x < 0 else 'INF'
	precision = 6
	sign = '-' if str(x).startswith('-') else ''
	if x == 0:
		return sign + '0'
	# Shortest digits for the given precision, as zend_dtoa(value, 2, precision) gives
	mantissa, exponent = ('%.*e' % (precision - 1, abs(x))).split('e')
	digits = mantissa.replace('.', '').rstrip('0') or '0'
	decpt = int(exponent) + 1
	if (decpt < -3) if decpt < 0 else (decpt > precision):
		# Exponential format, e.g. 1.0e+20
		decpt -= 1
		exp_sign = '-' if decpt < 0 else '+'
		return sign + digits[0] + '.' + (digits[1:] or '0') + 'e' + exp_sign + str(abs(decpt))
	if decpt < 0:
		return sign + '0.' + '0' * -decpt + digits
	# Standard format
	whole = (digits + '0' * decpt)[:decpt] if decpt else ''
	fraction = digits[decpt:]
	if fraction:
		return sign + (whole or '0') + '.' + fraction
	return sign + whole


def php_gmdate_c():
	return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S+00:00')


def php_print_r(value, indent=0):
	"""Like PHP's print_r($value, true) for json_decode() output: dicts print as stdClass objects."""
	if isinstance(value, dict):
		return 'stdClass Object\n' + _print_hash(value.items(), indent)
	if isinstance(value, list):
		return 'Array\n' + _print_hash(enumerate(value), indent)
	if value is True:
		return '1'
	if value is False or value is None:
		return ''
	if isinstance(value, float):
		return repr(value) if value != int(value) else str(int(value))
	return str(value)


def _print_hash(items, indent):
	text = ' ' * indent + '(\n'
	for key, item in items:
		text += ' ' * (indent + 4) + '[' + str(key) + '] => ' + php_print_r(item, indent + 8) + '\n'
	return text + ' ' * indent + ')\n'


def json_decode(text):
	"""Like PHP's json_decode() on gcc's diagnostics: None for empty or invalid input, strings as Latin-1."""
	try:
		decoded = json.loads(text.encode('latin-1').decode('utf-8'))
	except (UnicodeDecodeError, ValueError):
		return None

	def convert(value):
		if isinstance(value, str):
			return B(value)
		if isinstance(value, list):
			return [convert(v) for v in value]
		if isinstance(value, dict):
			return {B(k): convert(v) for k, v in value.items()}
		return value

	return convert(decoded)


class Lines:
	"""A PHP array of lines: reading a missing index gives '', writing one appends it, like PHP."""

	def __init__(self, lines):
		self.d = dict(enumerate(lines))

	def __getitem__(self, i):
		return self.d.get(i, '')

	def __setitem__(self, i, value):
		self.d[i] = value

	def __len__(self):
		return len(self.d)

	def values(self):
		return list(self.d.values())

	def reindex_non_empty(self):
		self.d = dict(enumerate(line for line in self.d.values() if len(line)))


# --- Main program ---

def main(argv):
	# Retrieve the parameters
	params = get_parameters(argv)
	# To keep track of how many passes
	pass_ = 0
	# Get the code
	code = read_file(params['-i'])
	# Preprocess to convert to FLT and clean up a bit
	lines = preprocess(code, pass_, params['-x'])
	# To keep track of any substitutions for postprocessing
	substitutions = []
	# Attempt a compile and process the errors until done
	while True:
		pass_ += 1
		done = compile_(lines, substitutions, pass_, params['-d'])
		if done or pass_ >= 50:
			break
	# Final passes to set global and static initializers
	if done:
		while True:
			pass_ += 1
			done = compile_(lines, substitutions, pass_, params['-d'], True)
			if done or pass_ >= 50:
				break
	if done:
		# Postprocess to restore substitutions and convert assignments to literals
		code = postprocess(lines, substitutions)
		write_file(params['-o'], code)
		for name in glob.glob('__FLT_TMP_*'):
			os.unlink(name)
	else:
		stderr('*** ERROR: conversion failure ***' + EOL
			+ 'Ensure the input has no errors or warnings when compiled normally.' + EOL
			+ 'Rerun with debug enabled "-d" and review STDERR output.' + EOL
			+ 'Also review the generated __FLT_TMP_* files for more information.' + EOL)
	# Done
	sys.exit(0 if done else 1)


# Converts the arguments to a dictionary for easier lookup, typically expects key/value pairs as '-<character> <argument>'
def get_parameters(argv):
	# None means standard input or output
	params = {'-d': 0, '-i': None, '-o': None, '-x': ''}
	i = 1
	while i < len(argv):
		working = argv[i]
		if len(working) == 2 and working[0] == '-':
			# Options not requiring an argument
			if working in ('-d', '-D'):
				params[working.lower()] = 1
			# Options requiring an argument
			elif working in ('-i', '-I', '-o', '-O', '-x', '-X'):
				if i + 1 < len(argv):
					i += 1
					params[working.lower()] = argv[i]
				else:
					stderr('Warning: option "' + working + '" requires an argument!' + EOL)
			else:
				base = os.path.basename(__file__)
				stdout(base + ' v' + FLT_VERSION + ' -- convert C code to use FLT and flt_* vs. float/double' + EOL
					+ EOL
					+ 'Usage: python3 ' + base + ' -h | [-d] [-i input] [-o output] [-x extra-gcc-options]' + EOL
					+ '  -h\t\toutput this message to standard output and exit' + EOL
					+ '  -d\t\toutput debug info to standard error' + EOL
					+ '  -i FILE\tinput file, default is standard input' + EOL
					+ '  -o FILE\toutput file, default is standard output' + EOL
					+ '  -x OPTIONS\textra options to pass to gcc' + EOL
					+ EOL
					+ 'Requirements:' + EOL
					+ "  - gcc v9.0 or later (v9.0+); uses the '-fdiagnostics-format=json' option" + EOL
					+ '  - Python v3.8 or later (v3.8+)' + EOL
					+ '  - the target compiler, e.g. cc65, should support an unsigned 32-bit integer' + EOL
					+ '    type, e.g. uint32_t' + EOL
					+ '  - the source code should be ANSI C or later; K&R will NOT be supported!' + EOL
					+ EOL
					+ 'Limitations:' + EOL
					+ '  - FLT corresponds to IEEE 754 single-precision floating point with one sign' + EOL
					+ '    bit, eight exponent bits, and 24 significand bits (23 explicitly stored).' + EOL
					+ '  - As well as single-precision floating point, double-precision floating point' + EOL
					+ '    literals, variables, and functions are also converted to FLT and flt_*. The' + EOL
					+ '    C standard only specifies that the type double provides at LEAST as much' + EOL
					+ '    precision as the type float, so this is permitted!' + EOL
					+ '  - The accuracy of FLT is NOT professional grade and should NOT be used in' + EOL
					+ '    mission critical applications where errors can have serious consequences!' + EOL
					+ '  - As well, FLT is NOT optimized for speed or space. It is basically a' + EOL
					+ '    temporary solution to provide floating point support in C compilers' + EOL
					+ '    currently lacking it.' + EOL
					+ "  - Currently gcc v9.0+ '-fdiagnostics-format=json' does not provide enough" + EOL
					+ '    information to parse certain constructions such as a cast spanning multiple' + EOL
					+ '    lines, or the scanf example below. It is recommended to thoroughly test the' + EOL
					+ '    programs after compiling to ensure correct functionality.' + EOL
					+ '  - Direct integer assignments to floating point like:' + EOL
					+ '        float f = 0, g = 1, h = 2;' + EOL
					+ "    aren't handled. Suggest using explicit floating point literals, for example:" + EOL
					+ '        float f = 0.0, g = 1f, h = 2e0;' + EOL
					+ '    This is recommended best practice anyway and avoids conversion warnings in' + EOL
					+ '    some compilers.' + EOL
					+ '  - I/O functions are limited in how many float parameters can be specified in' + EOL
					+ '    a single function call. For *printf, up to 15 "%e"/"%E" & five "%f"/"%F"' + EOL
					+ '    parameters, and for *scanf, up to five parameters of any format can be' + EOL
					+ '    specified.' + EOL
					+ '  - Some expressions involving *scanf may behave differently in FLT. In' + EOL
					+ '    particular, constructions like:' + EOL
					+ '        if (1 == scanf("%10f", &f)) { ... }' + EOL
					+ '    will be converted to incorrect code. The "1 ==" is problematic so rather' + EOL
					+ '    than trying to support this construction, suggest revising to something' + EOL
					+ '    like:' + EOL
					+ '        if (scanf("%10f", &f) == 1) { ... }' + EOL
					+ '  - Also note that FLT parameters in *scanf are handled as strings with reduced' + EOL
					+ '    criteria with respect to what is valid or not. So a call like:' + EOL
					+ '        sscanf("X Y Z", "%f %f %f", ...);' + EOL
					+ '    may return 3 indicating three "matches". A workaround is to use !isnan()' + EOL
					+ '    on each variable to confirm if it is valid.' + EOL
					+ '  - Similar to above, FLT parameters in *printf are also handled as strings, so' + EOL
					+ '    padding is restricted to spaces for FLT values.' + EOL
					+ '  - The variadic functions vprintf, vscanf, and related are not supported.' + EOL
					+ '  - The approximations used in atan and exp2 could display some accuracy issues' + EOL
					+ '    near boundary conditions. This also includes these dependent functions:' + EOL
					+ '    asin, acos, atan2, exp, exp10, pow, sinh, cosh, and tanh.' + EOL
					+ EOL
					+ 'Examples:' + EOL
					+ "  python3 flt.py -i eg/paranoia.c -o eg/paranoia-flt.c -x '-DNOSIGNAL -DSingle'" + EOL
					+ "  python3 flt.py -i eg/averages.c -o eg/averages-flt.c -x '-I cc65/include'" + EOL)
				sys.exit(1)
		else:
			stderr('Warning: input "' + working + '" ignored!' + EOL)
		i += 1
	# Done
	return params


def preprocess(code, pass_, extra):
	# List of (mostly) functions to replace
	fns = {
		'float': 'FLT',		'double': 'FLT',		'long FLT': 'long double',
		'DBL_MIN': 'FLT_MIN',	'DBL_TRUE_MIN': 'FLT_TRUE_MIN',	'DBL_MAX': 'FLT_MAX',	'DBL_EPSILON': 'FLT_EPSILON',
		'acosf?': 'flt_acos',	'acoshf?': 'flt_acosh',	'asinf?': 'flt_asin',		'asinhf?': 'flt_asinh',
		'atan2f?': 'flt_atan2',	'atanf?': 'flt_atan',	'atanhf?': 'flt_atanh',		'atoff?': 'flt_atof',
		'ceilf?': 'flt_ceil',	'cosf?': 'flt_cos',	'coshf?': 'flt_cosh',		'exp10f?': 'flt_exp10',
		'exp2f?': 'flt_exp2',	'expf?': 'flt_exp',	'fabsf?': 'flt_fabs',		'floorf?': 'flt_floor',
		'fmaxf?': 'flt_fmax',	'fminf?': 'flt_fmin',	'fmodf?': 'flt_fmod',		'frexpf?': 'flt_frexp',
		'fsgnf?': 'flt_fsgn',	'hypotf?': 'flt_hypot',	'isfinite': 'flt_isfinite',	'isinf': 'flt_isinf',
		'isnan': 'flt_isnan',	'isnormal': 'flt_isnormal',	'issubnormal': 'flt_issubnormal',	'iszero': 'flt_iszero',
		'ldexpf?': 'flt_ldexp',	'log10f?': 'flt_log10',	'log2f?': 'flt_log2',		'logf?': 'flt_log',
		'modff?': 'flt_modf',	'powf?': 'flt_pow',	'roundf?': 'flt_round',		'sinf?': 'flt_sin',
		'sinhf?': 'flt_sinh',	'sqrtf?': 'flt_sqrt',	'tanf?': 'flt_tan',		'tanhf?': 'flt_tanh',
		'truncf?': 'flt_trunc'
	}
	# First check if gcc is installed and is a supported version
	version = php_floatval(shell_exec('which gcc > /dev/null && gcc -dumpfullversion -dumpversion'))
	if version < 9.0:
		base = os.path.basename(__file__)
		if version:
			stderr('*** ERROR: gcc version is not supported ***' + EOL
				+ base + ' requires gcc v9.0 or later to be installed and accessible.' + EOL
				+ 'Currently installed is gcc v' + php_sprintf_float(version) + '.' + EOL)
		else:
			stderr('*** ERROR: gcc is not available ***' + EOL
				+ base + ' requires gcc v9.0 or later to be installed and accessible.' + EOL)
		# Not installed or not supported!
		sys.exit(1)
	# Comment out #include <math.h> and #include <float.h>!
	# The header file flt-parse.h also has code to prevent their inclusion.
	code = replace(r'(#\s*include\s*["<](?:math|float)\.h[">])', r'/* \1 */', code)
	# Normalize
	pass_ = ('0' + str(pass_))[-2:]
	# Files
	i_file = '__FLT_TMP_' + pass_ + '.c'
	o_file = '__FLT_TMP_' + pass_ + '.i'
	e_file = '__FLT_TMP_' + pass_ + '.txt'
	# Preprocess with gcc
	write_file(i_file, code)
	shell_exec('gcc -fdiagnostics-format=text -E -I. -include flt-parse.h -include flt.h ' + extra + ' ' + i_file + ' > ' + o_file + ' 2> ' + e_file)
	code = read_file(o_file)
	# Convert backslash and double quote escape sequences to octal, which unlike hex is limited to three digits,
	# then any unescaped double quote character constant, which would otherwise unbalance the strings hidden below
	code = code.replace('\\\\', '\\134').replace('\\"', '\\042').replace('\'"\'', '\'\\042\'')
	# Temporarily hide all strings
	matches = re.findall(r'"[^"]*"', code, re.ASCII)
	for index, string in enumerate(matches):
		code = code.replace(string, '__FLT_STR_' + ('00000000' + str(index))[-9:])
	# Replace existing functions
	for regex, fn in fns.items():
		code = replace(r'\b' + regex + r'\b', fn, code)
	# Substitute floating point literals
	code = replace('(' + FLT_LITERAL_REGEX + ')', r'flt_atof("\1")', code)
	# Remove unnecessary FLT casts
	code = replace(r'\(\s*' + FLT_TYPE_REGEX + r'\s*\)\s*flt_', 'flt_', code)
	# Restore the strings
	for index, string in enumerate(matches):
		code = code.replace('__FLT_STR_' + ('00000000' + str(index))[-9:], string)
	# Remove any blank lines and directives
	lines = [line for line in code.split(EOL) if len(line) and line[0] != '#']
	# Done, return the lines
	return Lines(lines)


def php_sprintf_float(value):
	# PHP's string conversion of a float, e.g. 8.5 or 8
	return str(int(value)) if value == int(value) else repr(value)


# Case labels for messages, converted to Latin-1 to compare with gcc's messages
M = {text: B(text) for text in (
	'expected declaration specifiers or ‘...’ before ‘*’ token',
	'‘_Bool’ cannot be defined via ‘typedef’',
	'assignment to ‘FILE *’ {aka ‘struct _FILE *’} from ‘int’ makes pointer from integer without a cast',
	'‘fastcall’ attribute ignored',
)}

# Patterns for messages, converted to Latin-1 to match gcc's messages
P = [B(pattern) for pattern in (
	r'incompatible types when assigning to type ‘' + INT_TYPE_REGEX + r'’ from type ‘FLT’',
	r'incompatible types when assigning to type ‘[_a-zA-Z0-9]+’ \{aka ‘' + INT_TYPE_REGEX + r'’\} from type ‘FLT’',
	r'incompatible types when assigning to type ‘FLT’ from type ‘' + INT_TYPE_REGEX + r'’',
	r'incompatible types when assigning to type ‘FLT’ from type ‘[_a-zA-Z0-9]+’ \{aka ‘' + INT_TYPE_REGEX + r'’\}',
	r'invalid operands to binary [-\+\*\/]=? \(have ‘FLT’ and ‘FLT’\)',
	r'invalid operands to binary (?:[<>]=?|[=!]=) \(have ‘FLT’ and ‘FLT’\)',
	r'invalid operands to binary [-\+\*\/<>=!]+ \(have ‘' + INT_TYPE_REGEX + r'’ and ‘FLT’\)',
	r'invalid operands to binary [-\+\*\/<>=!]+ \(have ‘[_a-zA-Z0-9]+’ \{aka ‘' + INT_TYPE_REGEX + r'’\} and ‘FLT’\)',
	r'invalid operands to binary [-\+\*\/<>=!]+ \(have ‘struct <anonymous>’ and ‘[^’]+’\)',
	r'invalid operands to binary [-\+\*\/<>=!]+ \(have ‘FLT’ and ‘' + INT_TYPE_REGEX + r'’\)',
	r'invalid operands to binary [-\+\*\/<>=!]+ \(have ‘FLT’ and ‘[_a-zA-Z0-9]+’ \{aka ‘' + INT_TYPE_REGEX + r'’\}\)',
	r'invalid operands to binary [-\+\*\/<>=!]+ \(have ‘[^’]+’ and ‘struct <anonymous>’\)',
	r'incompatible type for argument [0-9]+ of ‘flt_[^’]+’',
	r'incompatible type for argument [0-9]+ of ‘[^’]+’',
	r'expected ‘' + INT_TYPE_REGEX + r'’ but argument is of type ‘FLT’',
	r'expected ‘' + INT_TYPE_REGEX + r'’ \{aka ‘' + INT_TYPE_REGEX + r'’\} but argument is of type ‘FLT’',
	r'format ‘%l?[EeFfGg]’ expects argument of type ‘(?:float|double)’, but argument [0-9]+ has type ‘FLT’',
	r'format ‘%l?[EeFfGg]’ expects argument of type ‘(?:float|double) \*’, but argument [0-9]+ has type ‘FLT \*’',
	r'expected ‘=’, ‘,’, ‘;’, ‘asm’ or ‘__attribute__’ before ‘[^’]+’',
	r'conflicting types for built-in function ‘[^’]+’; expected ‘[^’]+’',
	r'incompatible types when initializing type ‘[^’]+’ using type ‘FLT’',
	r'overflow in conversion from ‘[^’]+’ to ‘short int’ changes value from',
	r'initialization of ‘[^’]+’ from ‘int’ makes pointer from integer without a cast',
	r'(?:incompatible)? *implicit declaration of (?:built-in)? *function ‘[^’]+’',
	r'unknown type name ‘[^’]+’',
	r'incompatible type for argument 1 of ‘flt_ftou?l’',
	r'^expected ‘FLT’ but argument is of type',
	r'incompatible type for argument 1 of ‘flt_cast’',
	r'incompatible types when returning type ‘FLT’ but ‘[^’]+’(?: \{aka ‘[^’]+’\})? was expected',
	r'incompatible types when returning type ‘[^’]+’(?: \{aka ‘[^’]+’\})? but ‘FLT’ was expected',
)]


def first_child(message):
	# PHP reads a missing child or message as null, i.e. ''
	children = message.get('children') or [{}]
	return {'message': children[0].get('message', '')}


def compile_(lines, substitutions, pass_, debug, final_passes=False):
	# Normalize
	pass_ = ('0' + str(pass_))[-2:]
	# To keep track of which lines were modified
	modified = []
	# To keep track of the initializers evaluated on each line, by position
	initializers = {}
	# Do a compile and get the messages
	i_file = '__FLT_TMP_' + pass_ + '.c'
	e_file = '__FLT_TMP_' + pass_ + '.json'
	write_file(i_file, EOL.join(lines.values()))
	# Suppress implicit-function-declaration and int-conversion because gcc 15 makes these warnings into errors; the final
	# passes compile as C89, as cc65 does, so that gcc also reports non-constant initializers of local arrays and structs
	shell_exec('gcc -Wno-error=implicit-function-declaration -Wno-error=int-conversion' + (' -std=gnu89 -Wpedantic' if final_passes else '') + ' -fdiagnostics-format=json -c ' + i_file + ' 2> ' + e_file)
	messages = json_decode(read_file(e_file)) or []
	# The final passes only set initializers, so keep only those messages
	if final_passes and messages:
		messages = [message for message in messages
			if message['message'] in ('initializer element is not constant', 'initializer element is not computable at load time')]
	# Join any multiline messages
	join_multiline_messages(lines, messages, modified)
	# Continue processing
	for message in messages:
		if debug:
			for location in message.get('locations', []):
				l, start, finish = get_token_extent(location)
				if l not in modified:
					stderr('line ' + str(l) + ' - ' + message['message'] + EOL
						+ lines[l] + EOL
						+ '.' * start + '*' * (finish - start + 1) + EOL)
		text = message['message']
		if text in ('initializer element is not constant', 'initializer element is not computable at load time'):
			if final_passes:
				process_initializer(lines, message, modified, initializers)
		elif text in ('invalid initializer', 'excess elements in struct initializer'):
			if not final_passes:
				process_integer_initializer(lines, message, modified, initializers)
		elif text == 'two or more data types in declaration specifiers':
			process_non_gcc_extension(lines, substitutions, message, modified)
		elif text == 'wrong type argument to unary minus':
			process_unary_minus(lines, message, modified)
		elif text == 'wrong type argument to unary plus':
			process_unary_plus(lines, message, modified)
		elif text == 'wrong type argument to unary exclamation mark':
			process_unary_exclamation_mark(lines, message, modified)
		elif text == 'wrong type argument to increment':
			process_increment_or_decrement(lines, message, modified, 'increment')
		elif text == 'wrong type argument to decrement':
			process_increment_or_decrement(lines, message, modified, 'decrement')
		elif text == 'conversion to non-scalar type requested':
			process_cast_conversion(lines, message, modified, FLT_TYPE_REGEX, 'flt_cast', 'flt_cast', False)
		elif text == 'aggregate value used where an integer was expected':
			process_cast_conversion(lines, message, modified, INT_TYPE_REGEX, 'flt_ftol', 'flt_ftoul', True)
		elif text == M['expected declaration specifiers or ‘...’ before ‘*’ token']:
			process_non_gcc_extension(lines, substitutions, message, modified)
		# Ignoring these cc65 vs. gcc incompatibilities
		elif text in (M['‘_Bool’ cannot be defined via ‘typedef’'],
				M['assignment to ‘FILE *’ {aka ‘struct _FILE *’} from ‘int’ makes pointer from integer without a cast'],
				'cast from pointer to integer of different size',
				'useless type name in empty declaration',
				M['‘fastcall’ attribute ignored']):
			if debug:
				process_ignored(message)
		else:
			# Needed for some cases
			fn1 = check_for_signed_or_unsigned(message, 'flt_ltof', 'flt_ultof')
			fn2 = check_for_signed_or_unsigned(message, 'flt_ftol', 'flt_ftoul')
			if match(P[0], text):
				process_assignment(lines, message, modified, fn2)
			elif match(P[1], text):
				process_assignment(lines, message, modified, fn2)
			elif match(P[2], text):
				process_assignment(lines, message, modified, fn1)
			elif match(P[3], text):
				process_assignment(lines, message, modified, fn1)
			elif match(P[4], text):
				process_arithmetic_binary_operands(lines, message, modified)
			elif match(P[5], text):
				process_comparison_binary_operands(lines, message, modified)
			elif match(P[6], text):
				process_first_operand(lines, message, modified, fn1)
			elif match(P[7], text):
				process_first_operand(lines, message, modified, fn1)
			elif match(P[8], text):
				process_cast(lines, message, modified, FLT_TYPE_REGEX)
			elif match(P[9], text):
				process_second_operand(lines, message, modified, fn1)
			elif match(P[10], text):
				process_second_operand(lines, message, modified, fn1)
			elif match(P[11], text):
				process_cast(lines, message, modified, FLT_TYPE_REGEX)
			elif match(P[25], text) and match(P[26], first_child(message)['message']):
				process_conversion_rename(lines, message, modified, '')
			elif match(P[27], text):
				process_conversion_rename(lines, message, modified, check_for_signed_or_unsigned(first_child(message), 'flt_ltof', 'flt_ultof'))
			elif match(P[12], text):
				process_incompatible_type(lines, message, modified, fn1)
			elif match(P[13], text) and (match(P[14], first_child(message)['message'])
					or match(P[15], first_child(message)['message'])):
				process_incompatible_type(lines, message, modified, check_for_signed_or_unsigned(first_child(message), 'flt_ftol', 'flt_ftoul'))
			elif match(P[16], text):
				process_printf_argument(lines, message, modified)
			elif match(P[17], text):
				process_scanf_argument(lines, message, modified)
			elif match(P[18], text):
				process_non_gcc_extension(lines, substitutions, message, modified)
			elif match(P[19], text):
				process_conflicting_types(lines, substitutions, message, modified)
			elif match(P[20], text):
				process_incompatible_type(lines, message, modified, fn2)
			elif match(P[28], text):
				process_incompatible_type(lines, message, modified, fn2)
			elif match(P[29], text):
				process_incompatible_type(lines, message, modified, fn1)
			elif match(P[21], text) and message['kind'] != 'error':
				if debug:
					process_ignored(message)
			elif match(P[22], text) and message['kind'] != 'error':
				if debug:
					process_ignored(message)
			elif match(P[23], text) and message['kind'] != 'error':
				if debug:
					process_ignored(message)
			elif match(P[24], text):
				if debug:
					process_ignored(message)
			elif message['kind'] == 'note':
				if debug:
					process_ignored(message)
			else:
				process_unhandled(message)
	# Replace the initializers evaluated on each line, from last to first so the earlier positions remain valid
	for l, replacements in initializers.items():
		for position in sorted(replacements, reverse=True):
			token, replacement = replacements[position]
			lines[l] = lines[l][:position] + replacement + lines[l][position + len(token):]
	# Tidy up
	if modified:
		lines.reindex_non_empty()
	# Done if no longer modified
	return not modified


def postprocess(lines, substitutions):
	# Get the code back
	code = EOL.join(lines.values())
	# Remove the cast markers, and the probe for casts to FLT, whose operands were already FLT
	code = code.replace(CAST_MARKER, '').replace('FLT flt_cast(FLT f);' + EOL, '').replace('flt_cast(', '(')
	# Correct the typedef for FLT
	comment = '/* Converted to FLT using ' + os.path.basename(__file__) + ' v' + FLT_VERSION + ' on ' + php_gmdate_c() + ' */'
	code = replace(r'typedef struct \{short : 16, : 16;\} FLT;', lambda m: comment, code)
	code = replace(r'(typedef enum \{E_INFINITE = 1, E_NAN, E_NORMAL, E_SUBNORMAL, E_ZERO\} E_CLASS;)', lambda m: 'typedef uint32_t FLT;' + EOL + m.group(1), code)

	# Convert flt_atof("###"), flt_ltof(###), and flt_ultof(###) to compatible literals
	def literal(m):
		return '0x' + php_pack_g_hex(replace(r'\s', '', m.group(1))) + ' /* ' + m.group(1) + ' */'

	code = replace(r'flt_atof\(\s*"([^"]+)"\s*\)', literal, code)
	code = replace(r'flt_u?ltof\(\s*([-+]?\s*[0-9]+)\s*\)', literal, code)
	# Restore substitutions
	for substitution in reversed(substitutions):
		code = code.replace(substitution[0], substitution[1])
	return code


def get_token_extent(location):
	line = 0
	min_ = +GETRANDMAX
	max_ = -min_
	for property_ in ('caret', 'start', 'finish'):
		if property_ in location:
			t = location[property_]
			line = t['line'] - 1
			c = t['byte-column'] - 1
			if min_ > c:
				min_ = c
			if max_ < c:
				max_ = c
	return line, min_, max_


# Gets the value of an ASCII character constant, e.g. 'A', '\n', '\042', or '\x41', otherwise None
def character_constant_value(token):
	escapes = {'n': 10, 't': 9, 'r': 13, 'a': 7, 'b': 8, 'f': 12, 'v': 11, '\\': 92, "'": 39, '"': 34, '?': 63}
	value = None
	m = re.match(r"'([^\\'])'\Z", token, re.ASCII)
	if m:
		value = ord(m.group(1))
	elif re.match(r"'\\([0-7]{1,3})'\Z", token, re.ASCII):
		value = int(re.match(r"'\\([0-7]{1,3})'\Z", token, re.ASCII).group(1), 8)
	elif re.match(r"'\\x([0-9a-fA-F]{1,2})'\Z", token, re.ASCII):
		value = int(re.match(r"'\\x([0-9a-fA-F]{1,2})'\Z", token, re.ASCII).group(1), 16)
	elif re.match(r"'\\([ntrabfv\\'\"?])'\Z", token, re.ASCII):
		value = escapes[re.match(r"'\\([ntrabfv\\'\"?])'\Z", token, re.ASCII).group(1)]
	return value if value is not None and value < 128 else None


# Gets the length of a cast operand: any prefix operators, a name, number, quoted constant, or parenthesized expression,
# then any calls, subscripts, members, and postfix operators, otherwise zero
def get_cast_operand_length(input_, start):
	limit = len(input_)
	i = start

	def word(c):
		return c.isascii() and (c.isalnum() or c == '_')

	def space(c):
		return c in ' \t\n\r\x0b\f'

	while i < limit and input_[i] in '-+!~*&':
		i += 1
		while i < limit and space(input_[i]):
			i += 1
	if i < limit and word(input_[i]):
		i += 1
		while i < limit and word(input_[i]):
			i += 1
	elif i < limit and input_[i] in '(\'"':
		length = get_group_length(input_, i)
		# Another cast? Then include its operand
		if re.match(r'\(\s*(?:' + FLT_TYPE_REGEX + '|' + INT_TYPE_REGEX + r')\s*\)\Z', input_[i:i + length], re.ASCII):
			j = i + length
			while j < limit and space(input_[j]):
				j += 1
			operand = get_cast_operand_length(input_, j)
			if operand:
				return j + operand - start
		i += length
	else:
		return 0
	return i + get_postfix_length(input_, i) - start


# Gets the length of any calls, subscripts, members, and postfix operators
def get_postfix_length(input_, start):
	limit = len(input_)
	i = start

	def word(c):
		return c.isascii() and (c.isalnum() or c == '_')

	def space(c):
		return c in ' \t\n\r\x0b\f'

	while True:
		j = i
		while j < limit and space(input_[j]):
			j += 1
		if j < limit and input_[j] in '([':
			i = j + get_group_length(input_, j)
		elif j < limit and (input_[j] == '.' or input_[j:j + 2] == '->'):
			i = j + (1 if input_[j] == '.' else 2)
			while i < limit and space(input_[i]):
				i += 1
			while i < limit and word(input_[i]):
				i += 1
		elif input_[j:j + 2] in ('++', '--'):
			i = j + 2
		else:
			break
	return i - start


# Extends a token to include any calls, subscripts, members, and postfix operators following it
def get_token_with_postfix(input_, token):
	position = input_.find(token)
	return input_[position:position + len(token) + get_postfix_length(input_, position + len(token))]


# Gets the length of a parenthesized or bracketed group, or quoted constant, starting at the opening character
def get_group_length(input_, start):
	level = 0
	limit = len(input_)
	i = start
	while i < limit:
		c = input_[i]
		if c in ('"', "'"):
			i += 1
			while i < limit and input_[i] != c:
				if input_[i] == '\\':
					i += 1
				i += 1
			if not level:
				break
		elif c in ('(', '['):
			level += 1
		elif c in (')', ']'):
			level -= 1
			if not level:
				break
		i += 1
	return min(i + 1, limit) - start


# Gets the length of an initializer, up to the next comma, semicolon, or closing brace, outside parentheses and quotes
def get_initializer_length(input_, start):
	level = 0
	limit = len(input_)
	i = start
	while i < limit:
		c = input_[i]
		if c in ('"', "'"):
			# Skip to the closing quote
			i += 1
			while i < limit and input_[i] != c:
				if input_[i] == '\\':
					i += 1
				i += 1
		elif c in ('(', '[', '{'):
			level += 1
		elif c in (')', ']', '}'):
			if not level:
				break
			level -= 1
		elif c in (',', ';') and not level:
			break
		i += 1
	return i - start


# Can get simple tokens, e.g. numbers and variables
def get_previous_token(input_, allow=''):
	allow = list(allow)
	token = ''
	input_ = php_trim(input_)
	# Get trailing )
	i = len(input_) - 1
	c = 0
	while i >= 0 and input_[i] in (')', ' ', '\t'):
		token = input_[i] + token
		c += 1
		i -= 1
	# Get token
	while i >= 0 and (match('[A-Za-z0-9_]', input_[i]) or input_[i] in allow):
		token = input_[i] + token
		i -= 1
	# Get leading (
	while i >= 0 and c > 0 and input_[i] in ('(', ' ', '\t'):
		token = input_[i] + token
		c -= 1
		i -= 1
	return token


# Like explode($separator, $string, $limit = 2) but from the right, e.g. SPT('-', 'a-b-c-d') => ['a-b-c', 'd']
def split_previous_token(token, input_):
	working = input_.split(token)
	last = working.pop()
	return token.join(working), last


# Can get simple tokens and flt_* expressions
def get_next_token(input_, fn='flt_'):
	token = ''
	input_ = php_trim(input_)
	limit = len(input_)
	# Allow leading signs and spaces
	i = 0
	while i < limit and match(r'[-+\s]', input_[i]):
		token += input_[i]
		i += 1
	while i < limit and match('[A-Za-z0-9_]', input_[i]):
		token += input_[i]
		i += 1
	# Function?
	if token.startswith(fn) or (i < limit and input_[i] == '('):
		# Append any whitespace
		while i < limit and match(r'\s', input_[i]):
			token += input_[i]
			i += 1
		# Append the function parameters, including any inner function calls
		if i < limit and input_[i] == '(':
			level = 0
			while i < limit:
				token += input_[i]
				if input_[i] == '(':
					level += 1
				elif input_[i] == ')':
					level -= 1
				if not level:
					break
				i += 1
			# Didn't find the end, so clear the token
			if level:
				token = ''
		# Didn't find the start, so clear the token
		else:
			token = ''
	return token


def check_for_signed_or_unsigned(message, signed, unsigned):
	return unsigned if ('unsigned' in message['message'] or match('uint[0-9]+_t', message['message'])) else signed


def merge_next_line(lines, modified, i):
	j = i + 1
	if j < len(lines):
		lines[i] = lines[i] + ' ' + php_trim(lines[j])
		modified.append(i)
		lines[j] = ''
		modified.append(j)


def merge_previous_line(lines, modified, i):
	j = i - 1
	if j >= 0:
		lines[j] = lines[j] + ' ' + php_trim(lines[i])
		modified.append(j)
		lines[i] = ''
		modified.append(i)


def join_multiline_messages(lines, messages, modified):
	for message in messages:
		min_ = +GETRANDMAX
		max_ = -min_
		for location in message.get('locations', []):
			for property_ in ('caret', 'start', 'finish'):
				if property_ in location:
					t = location[property_]
					l = t['line'] - 1
					if min_ > l:
						min_ = l
					if max_ < l:
						max_ = l
		# Multiline?
		if min_ < max_:
			modified.append(min_)
			for l in range(min_ + 1, max_ + 1):
				lines[min_] = lines[min_] + ' ' + php_trim(lines[l])
				lines[l] = ''
				modified.append(l)


# --- Evaluating initializers, in place of PHP's eval() of the flt_* functions it defines ---

class EvaluationError(Exception):
	"""Raised where PHP's eval() would throw: parse errors, unknown names, division by zero, etc."""


def _php_number(result):
	# PHP integers overflow to floats
	if isinstance(result, int) and not -2**63 <= result < 2**63:
		return float(result)
	return result


def _php_arith(op, a, b):
	a = a if isinstance(a, (int, float)) and not isinstance(a, bool) else php_floatval(a)
	b = b if isinstance(b, (int, float)) and not isinstance(b, bool) else php_floatval(b)
	if op == '+':
		return _php_number(a + b)
	if op == '-':
		return _php_number(a - b)
	if op == '*':
		return _php_number(a * b)
	if op == '/':
		if b == 0:
			raise EvaluationError('Division by zero')
		if isinstance(a, int) and isinstance(b, int) and a % b == 0:
			return a // b
		return a / b
	raise EvaluationError('Unsupported operator')


# The functions flt.php defines for eval(); PHP function names are case-insensitive
_FUNCTIONS = {
	'flt_atof': (1, lambda a: php_floatval(a)),
	'flt_ltof': (1, lambda a: php_floatval(a)),
	'flt_ultof': (1, lambda a: php_floatval(a)),
	'flt_add': (2, lambda a, b: _php_arith('+', a, b)),
	'flt_subtract': (2, lambda a, b: _php_arith('-', a, b)),
	'flt_multiply': (2, lambda a, b: _php_arith('*', a, b)),
	'flt_divide': (2, lambda a, b: _php_arith('/', a, b)),
	'flt_negated': (1, lambda a: _php_arith('-', 0, a) if not (isinstance(a, float) and a == 0) else -a),
}

_CONSTANTS = {'true': True, 'false': False, 'null': None, 'inf': float('inf'), 'nan': float('nan')}

_TOKEN = re.compile(r'\s*(?:(?P<number>0[xX][0-9a-fA-F]+|0[bB][01]+|(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)(?![A-Za-z0-9_])'
	r'|(?P<string>"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\')|(?P<name>[A-Za-z_][A-Za-z0-9_]*)|(?P<op>[-+*/(),]))', re.ASCII | re.DOTALL)


def php_evaluate(expression):
	"""Evaluates the expression as eval('return '.$expression.';') would with the flt_* functions above."""
	tokens = []
	position = 0
	while position < len(expression):
		if not expression[position:].strip():
			break
		m = _TOKEN.match(expression, position)
		if not m:
			raise EvaluationError('Syntax error')
		tokens.append((m.lastgroup, m.group(m.lastgroup)))
		position = m.end()
	tokens.append(('end', ''))
	index = 0

	def peek():
		return tokens[index]

	def take():
		nonlocal index
		token = tokens[index]
		index += 1
		return token

	def expect(op):
		if take() != ('op', op):
			raise EvaluationError('Syntax error')

	def expr():
		value = term()
		while peek() in (('op', '+'), ('op', '-')):
			value = _php_arith(take()[1], value, term())
		return value

	def term():
		value = unary()
		while peek() in (('op', '*'), ('op', '/')):
			value = _php_arith(take()[1], value, unary())
		return value

	def unary():
		if peek() == ('op', '-'):
			take()
			value = unary()
			return -value if isinstance(value, float) else _php_arith('*', -1, value)
		if peek() == ('op', '+'):
			take()
			value = unary()
			return value if isinstance(value, (int, float)) and not isinstance(value, bool) else _php_arith('+', 0, value)
		return primary()

	def primary():
		kind, text = take()
		if kind == 'number':
			if text[:2] in ('0x', '0X'):
				return _php_number(int(text, 16))
			if text[:2] in ('0b', '0B'):
				return _php_number(int(text, 2))
			if re.fullmatch('[0-9]+', text):
				# PHP reads a leading zero as octal
				if len(text) > 1 and text[0] == '0':
					if not re.fullmatch('[0-7]+', text):
						raise EvaluationError('Invalid numeric literal')
					return _php_number(int(text, 8))
				return _php_number(int(text))
			return float(text)
		if kind == 'string':
			body = text[1:-1]
			if text[0] == '"':
				body = re.sub(r'\\(.)', lambda m: {'n': '\n', 't': '\t', 'r': '\r', 'v': '\x0b', 'f': '\f', '\\': '\\', '"': '"', '$': '$'}.get(m.group(1), m.group(0)), body, flags=re.DOTALL)
			else:
				body = re.sub(r"\\([\\'])", r'\1', body)
			return body
		if kind == 'name':
			if peek() == ('op', '('):
				take()
				args = []
				if peek() != ('op', ')'):
					args.append(expr())
					while peek() == ('op', ','):
						take()
						args.append(expr())
				expect(')')
				function = _FUNCTIONS.get(text.lower())
				if function is None or len(args) < function[0]:
					raise EvaluationError('Call to undefined function or too few arguments')
				# PHP ignores extra arguments to user functions
				return function[1](*args[:function[0]])
			if text.lower() in _CONSTANTS:
				return _CONSTANTS[text.lower()]
			raise EvaluationError('Undefined constant')
		if (kind, text) == ('op', '('):
			value = expr()
			expect(')')
			return value
		raise EvaluationError('Syntax error')

	value = expr()
	if peek() != ('end', ''):
		raise EvaluationError('Syntax error')
	return value


def process_initializer(lines, message, modified, initializers):
	if len(message.get('locations', [])) == 1:
		l, start, finish = get_token_extent(message.get('locations', [])[0])
		# Evaluate every initializer on the line in the same pass: once one is replaced, gcc reads the next ones as
		# initializing the members of the parse FLT struct, and no longer reports them as not constant
		if l not in modified or l in initializers:
			line = lines[l]
			p = php_substr(line, start)
			# Evaluate the initializer if possible
			token = get_next_token(p)
			if token != '':
				try:
					result = php_evaluate(token)
					if php_is_numeric(result):
						# Replace only this occurrence, after the other messages are processed
						initializers.setdefault(l, {})[line.find(token, start)] = (token, '0x' + php_pack_g_hex(result) + ' /* ' + php_sprintf_g(result) + ' */')
						if l not in modified:
							modified.append(l)
				except EvaluationError:
					process_unhandled(message)
			elif l not in initializers:
				# Can find anything? Might be on the next line.
				merge_next_line(lines, modified, l)
	else:
		process_unhandled(message)


def _extents(message):
	"""The operator (O), and left (P) and right (Q) operands, as the PHP switch with fall-through sets them."""
	o = p = q = -1
	o_start = o_finish = p_start = p_finish = q_start = q_finish = None
	count = len(message.get('locations', []))
	if count == 3:
		q, q_start, q_finish = get_token_extent(message.get('locations', [])[2])
	if count in (2, 3):
		p, p_start, p_finish = get_token_extent(message.get('locations', [])[1])
	if count in (1, 2, 3):
		o, o_start, o_finish = get_token_extent(message.get('locations', [])[0])
	return o, o_start, o_finish, p, p_start, p_finish, q, q_start, q_finish


def process_integer_initializer(lines, message, modified, initializers):
	if len(message.get('locations', [])) == 1:
		l, start, finish = get_token_extent(message.get('locations', [])[0])
		# Convert every integer initializer on the line in the same pass, as for process_initializer
		if l not in modified or l in initializers:
			line = lines[l]
			token = php_rtrim(php_substr(line, start, get_initializer_length(line, start)))
			if token != '':
				value = fn = ''
				# An integer literal or ASCII character constant is written in decimal, which postprocess converts to an
				# FLT literal
				m = re.match(r'([-+]?)\s*(0[xX][0-9a-fA-F]+|0[0-7]*|[1-9][0-9]*)([uUlL]*)\Z', token, re.ASCII)
				c = character_constant_value(token)
				if m:
					digits = m.group(2)
					base = 16 if digits[:2] in ('0x', '0X') else 8 if digits.startswith('0') else 10
					value = m.group(1) + str(int(digits, base))
					fn = 'flt_ultof' if 'u' in m.group(3).lower() else 'flt_ltof'
				elif c is not None:
					value = str(c)
					fn = 'flt_ltof'
				elif re.match(r'[A-Za-z0-9_\s()+*-]+\Z', token, re.ASCII):
					# Only names, numbers, +, -, *, and parentheses, which evaluate as in C for any final passes
					value = token
					fn = 'flt_ltof'
				if fn != '':
					# Replace only this occurrence, after the other messages are processed
					initializers.setdefault(l, {})[start] = (token, fn + '(' + value + ')')
					if l not in modified:
						modified.append(l)
				else:
					process_unhandled(message)
			else:
				process_unhandled(message)
	else:
		process_unhandled(message)


def process_arithmetic_binary_operands(lines, message, modified):
	operators = {
		'+': 'flt_add',		'-': 'flt_subtract',		'*': 'flt_multiply',		'/': 'flt_divide',
		'+=': 'flt_add_into',	'-=': 'flt_subtract_into',	'*=': 'flt_multiply_into',	'/=': 'flt_divide_into'
	}
	o, o_start, o_finish, p, p_start, p_finish, q, q_start, q_finish = _extents(message)
	op = fn = ''
	if o >= 0 and o not in modified:
		op = php_substr(lines[o], o_start, o_finish - o_start + 1)
		fn = operators.get(op, '')
	amp = '&' if len(op) == 2 else ''
	# O is the operator, P is the left operand, Q is the right operand
	if o >= 0 and p >= 0 and q >= 0:
		if o not in modified and p not in modified and q not in modified:
			# Work in reverse right (Q) - operator (O) - left (P), so that the indices are still valid
			line = lines[q]
			lines[q] = php_substr(line, 0, q_finish + 1) + ')' + php_substr(line, q_finish + 1)
			modified.append(q)
			line = lines[o]
			lines[o] = php_substr(line, 0, o_start) + ',' + php_substr(line, o_finish + 1)
			modified.append(o)
			line = lines[p]
			lines[p] = php_substr(line, 0, p_start) + fn + '(' + amp + php_substr(line, p_start)
			modified.append(p)
	# O is the operator, P is the left or right operand
	elif o >= 0 and p >= 0:
		if o not in modified and p not in modified:
			# Have the right operand, need the left, expected to be simple
			if p > o or p_start > o_start:
				left = get_previous_token(php_substr(lines[o], 0, o_start))
				if left != '':
					# Work in reverse right (P) - operator (O) - left, so that the indices are still valid
					line = lines[p]
					lines[p] = php_substr(line, 0, p_finish + 1) + ')' + php_substr(line, p_finish + 1)
					modified.append(p)
					line = lines[o]
					working = split_previous_token(left, php_substr(line, 0, o_start))
					lines[o] = working[0] + fn + '(' + amp + left + working[1] + ',' + php_substr(line, o_finish + 1)
					modified.append(o)
				else:
					# Can't find the left operand, might be on the previous line
					merge_previous_line(lines, modified, o)
			# Have the left operand, need the right, expected to be simple
			elif p < o or p_start < o_start:
				right = get_next_token(php_substr(lines[o], o_finish + 1))
				if right != '':
					# Work in reverse right - operator (O) - left (P), so that the indices are still valid
					line = lines[o]
					working = php_explode(right, php_substr(line, o_finish + 1), 2)
					lines[o] = php_substr(line, 0, o_start) + ',' + working[0] + right + ')' + (working[1] if len(working) > 1 else '')
					modified.append(o)
					line = lines[p]
					lines[p] = php_substr(line, 0, p_start) + fn + '(' + amp + php_substr(line, p_start)
					modified.append(p)
				else:
					# Can't find the right operand, might be on the next line
					merge_next_line(lines, modified, o)
			else:
				process_unhandled(message)
	# O is the operator, both operands are expected to be simple
	elif o >= 0:
		if o not in modified:
			line = lines[o]
			p1 = php_substr(line, 0, o_start)
			left = get_previous_token(p1)
			p2 = php_substr(line, o_finish + 1)
			right = get_next_token(p2)
			if left != '' and right != '':
				working = split_previous_token(left, p1)
				p1 = working[0] + fn + '(' + amp + left + working[1] + ','
				working = php_explode(right, p2, 2)
				p2 = working[0] + right + ')' + (working[1] if len(working) > 1 else '')
				lines[o] = p1 + p2
				modified.append(o)
			else:
				# Can't find all the operands, might be on the next or the previous line
				if right == '':
					merge_next_line(lines, modified, o)
				if left == '':
					merge_previous_line(lines, modified, o)
	else:
		process_unhandled(message)


def process_comparison_binary_operands(lines, message, modified):
	comparisons = {
		'==': 'E_EQUAL_TO',
		'<': 'E_LESS_THAN',
		'>': 'E_GREATER_THAN',
		'<=': 'E_LESS_THAN_OR_EQUAL_TO',
		'>=': 'E_GREATER_THAN_OR_EQUAL_TO',
		'!=': 'E_NOT_EQUAL_TO'
	}
	o, o_start, o_finish, p, p_start, p_finish, q, q_start, q_finish = _extents(message)
	cmp = ''
	if o >= 0 and o not in modified:
		op = php_substr(lines[o], o_start, o_finish - o_start + 1)
		cmp = comparisons.get(op, '')
	# O is the operator, P is the left operand, Q is the right operand
	if o >= 0 and p >= 0 and q >= 0:
		if o not in modified and p not in modified and q not in modified:
			# Work in reverse right (Q) - operator (O) - left (P), so that the indices are still valid
			line = lines[q]
			lines[q] = php_substr(line, 0, q_finish + 1) + ',' + cmp + ')' + php_substr(line, q_finish + 1)
			modified.append(q)
			line = lines[o]
			lines[o] = php_substr(line, 0, o_start) + ',' + php_substr(line, o_finish + 1)
			modified.append(o)
			line = lines[p]
			lines[p] = php_substr(line, 0, p_start) + 'flt_compare(' + php_substr(line, p_start)
			modified.append(p)
	# O is the operator, P is the left or right operand
	elif o >= 0 and p >= 0:
		if o not in modified and p not in modified:
			# Have the right operand, need the left, expected to be simple
			if p > o or p_start > o_start:
				left = get_previous_token(php_substr(lines[o], 0, o_start))
				if left != '':
					# Work in reverse right (P) - operator (O) - left, so that the indices are still valid
					line = lines[p]
					lines[p] = php_substr(line, 0, p_finish + 1) + ',' + cmp + ')' + php_substr(line, p_finish + 1)
					modified.append(p)
					line = lines[o]
					working = split_previous_token(left, php_substr(line, 0, o_start))
					lines[o] = working[0] + 'flt_compare(' + left + working[1] + ',' + php_substr(line, o_finish + 1)
					modified.append(o)
				else:
					# Can't find the left operand, might be on the previous line
					merge_previous_line(lines, modified, o)
			# Have the left operand, need the right, expected to be simple
			elif p < o or p_start < o_start:
				right = get_next_token(php_substr(lines[o], o_finish + 1))
				if right != '':
					# Work in reverse right - operator (O) - left (P), so that the indices are still valid
					line = lines[o]
					working = php_explode(right, php_substr(line, o_finish + 1), 2)
					lines[o] = php_substr(line, 0, o_start) + ',' + working[0] + right + ',' + cmp + ')' + (working[1] if len(working) > 1 else '')
					modified.append(o)
					line = lines[p]
					lines[p] = php_substr(line, 0, p_start) + 'flt_compare(' + php_substr(line, p_start)
					modified.append(p)
				else:
					# Can't find the right operand, might be on the next line
					merge_next_line(lines, modified, o)
			else:
				process_unhandled(message)
	# O is the operator, both operands are expected to be simple
	elif o >= 0:
		if o not in modified:
			line = lines[o]
			p1 = php_substr(line, 0, o_start)
			left = get_previous_token(p1)
			p2 = php_substr(line, o_finish + 1)
			right = get_next_token(p2)
			if left != '' and right != '':
				working = split_previous_token(left, p1)
				p1 = working[0] + 'flt_compare(' + left + working[1] + ','
				working = php_explode(right, p2, 2)
				p2 = working[0] + right + ',' + cmp + ')' + (working[1] if len(working) > 1 else '')
				lines[o] = p1 + p2
				modified.append(o)
			else:
				# Can't find all the operands, might be on the next or the previous line
				if right == '':
					merge_next_line(lines, modified, o)
				if left == '':
					merge_previous_line(lines, modified, o)
	else:
		process_unhandled(message)


def process_unary_minus(lines, message, modified):
	if len(message.get('locations', [])) == 1:
		l, start, finish = get_token_extent(message.get('locations', [])[0])
		if l not in modified:
			line = lines[l]
			p1 = php_substr(line, 0, start)
			p2 = php_substr(line, finish + 1)
			# Update a literal
			if php_substr(php_trim(p2), 0, 10) == 'flt_atof("':
				working = php_explode('flt_atof("', p2, 2)
				p2 = working[0] + 'flt_atof("-' + (working[1] if len(working) > 1 else '')
				lines[l] = p1 + p2
				modified.append(l)
			else:
				token = get_next_token(p2)
				# Update an expression
				if token != '':
					token = get_token_with_postfix(p2, token)
					working = php_explode(token, p2, 2)
					p2 = working[0] + 'flt_negated(' + token + ')' + (working[1] if len(working) > 1 else '')
					lines[l] = p1 + p2
					modified.append(l)
				else:
					# Can find anything? Might be on the next line.
					merge_next_line(lines, modified, l)
	else:
		process_unhandled(message)


def process_unary_plus(lines, message, modified):
	if len(message.get('locations', [])) == 1:
		# Just get rid of the plus sign!
		l, start, finish = get_token_extent(message.get('locations', [])[0])
		if l not in modified:
			line = lines[l]
			lines[l] = php_substr(line, 0, start) + php_substr(line, finish + 1)
			modified.append(l)
	else:
		process_unhandled(message)


def process_unary_exclamation_mark(lines, message, modified):
	if len(message.get('locations', [])) == 1:
		l, start, finish = get_token_extent(message.get('locations', [])[0])
		if l not in modified:
			line = lines[l]
			p1 = php_substr(line, 0, start)
			p2 = php_substr(line, finish + 1)
			token = get_next_token(p2)
			# Update an expression
			if token != '':
				token = get_token_with_postfix(p2, token)
				working = php_explode(token, p2, 2)
				p2 = working[0] + 'flt_iszero(' + token + ')' + (working[1] if len(working) > 1 else '')
				lines[l] = p1 + p2
				modified.append(l)
			else:
				# Can find anything? Might be on the next line.
				merge_next_line(lines, modified, l)
	else:
		process_unhandled(message)


def process_increment_or_decrement(lines, message, modified, op):
	if len(message.get('locations', [])) == 1:
		l, start, finish = get_token_extent(message.get('locations', [])[0])
		if l not in modified:
			line = lines[l]
			p1 = php_substr(line, 0, start)
			p2 = php_substr(line, finish + 1)
			token = get_previous_token(p1)
			if token != '':
				working = split_previous_token(token, p1)
				p1 = working[0] + 'flt_post_' + op + '(&' + token + ')' + working[1]
				lines[l] = p1 + p2
				modified.append(l)
			else:
				token = get_next_token(p2)
				if token != '':
					working = php_explode(token, p2, 2)
					p2 = working[0] + 'flt_pre_' + op + '(&' + token + ')' + (working[1] if len(working) > 1 else '')
					lines[l] = p1 + p2
					modified.append(l)
				else:
					# Didn't find anything? Likely across multiple lines, gcc doesn't give enough info to address this case
					process_unhandled(message)
	else:
		process_unhandled(message)


def process_cast_conversion(lines, message, modified, regex, signed, unsigned, keep_cast):
	for location in message.get('locations', []):
		# gcc locates the statement, so convert the first cast after its start, unless already converted
		l, start, finish = get_token_extent(location)
		if l not in modified:
			line = lines[l]
			m = re.compile(r'\(\s*(' + regex + r')\s*\)(?!' + re.escape(CAST_MARKER) + r')\s*', re.ASCII).search(line, max(start, 0))
			length = get_cast_operand_length(line, m.end()) if m else 0
			if length:
				type_ = php_trim(m.group(1))
				fn = unsigned if ('unsigned' in type_ or match('uint[0-9]+_t', type_)) else signed
				# Keep an integer cast, e.g. for (char), marked so it isn't converted again
				lines[l] = line[:m.start()] + ('(' + type_ + ')' + CAST_MARKER if keep_cast else '') \
					+ fn + '(' + line[m.end():m.end() + length] + ')' + line[m.end() + length:]
				modified.append(l)
			else:
				# Didn't find anything? Likely a cast across multiple lines, gcc doesn't give enough info to address this case
				process_unhandled(message)


def process_conversion_rename(lines, message, modified, fn):
	# Renames the conversion of a cast's operand: to the conversion for its type for a cast to FLT, or removes it for a
	# cast to an integer of an operand that wasn't FLT, i.e. another cast
	if len(message.get('locations', [])) == 1:
		l, start, finish = get_token_extent(message.get('locations', [])[0])
		if l not in modified:
			line = lines[l]
			m = re.search(r'(flt_(?:ftou?l|cast))\s*\(\s*\Z', php_substr(line, 0, start), re.ASCII)
			if m:
				lines[l] = line[:m.start(1)] + fn + line[m.end(1):]
				modified.append(l)
			else:
				process_unhandled(message)
	else:
		process_unhandled(message)


def process_cast(lines, message, modified, regex):
	for location in message.get('locations', []):
		# Remove the cast!
		l, start, finish = get_token_extent(location)
		if l not in modified:
			line = lines[l]
			lines[l], count = re.subn(r'\(\s*' + regex + r'\s*\)', '', line, count=1, flags=re.ASCII)
			if count:
				modified.append(l)
			# Didn't find anything? Likely a cast across multiple lines, gcc doesn't give enough info to address this case
			else:
				process_unhandled(message)


def process_incompatible_type(lines, message, modified, fn):
	if len(message.get('locations', [])) == 1:
		l, start, finish = get_token_extent(message.get('locations', [])[0])
		if l not in modified:
			process_complex_operand(lines, modified, l, start, finish, fn)
	else:
		process_unhandled(message)


def process_printf_argument(lines, message, modified):
	if len(message.get('locations', [])) == 2:
		l, f_start, f_finish = get_token_extent(message.get('locations', [])[0])
		l, s_start, s_finish = get_token_extent(message.get('locations', [])[1])
		if l not in modified:
			# Set up the formats, precision to no more than nine places
			parsed = parse_format(php_substr(lines[l], f_start, f_finish - f_start + 1))
			left, padding, width, signed, precision, specifier = (parsed[k] for k in ('lft', 'pdd', 'wdt', 'sgn', 'prc', 'spc'))
			fmt1 = '%' + left + padding + width + 's'
			fmt2 = '%' + signed + ('.9' if len(precision) > 2 else precision) + specifier
			line = lines[l]
			src = php_substr(line, s_start, s_finish - s_start + 1)
			p1 = php_substr(line, 0, f_start)
			p2 = php_substr(line, f_finish + 1, s_start - f_finish - 1)
			p3 = php_substr(line, s_finish + 1)
			lines[l] = p1 + fmt1 + p2 + 'flt_ftoa(' + src + ',"' + fmt2 + '")' + p3
			modified.append(l)
	else:
		process_unhandled(message)


def process_scanf_argument(lines, message, modified):
	# Will need these
	scn = 'scanf'
	gsb = 'flt_get_scanf_buffer'
	lsr = 'g_flt_last_scanf_result'
	if len(message.get('locations', [])) == 2:
		l, f_start, f_finish = get_token_extent(message.get('locations', [])[0])
		l, d_start, d_finish = get_token_extent(message.get('locations', [])[1])
		if l not in modified:
			line = lines[l]
			# Check if scanf is on the same line
			scanf = php_substr(line, 0, f_start).rfind(scn)
			if scanf != -1:
				expression = get_next_token(php_substr(line, scanf), scn)
				# Check for the end of the expression (PHP treats '0' as false)
				if expression not in ('', '0'):
					# Set up the format, max and default of 50 characters
					parsed = parse_format(php_substr(lines[l], f_start, f_finish - f_start + 1))
					width = parsed['wdt']
					if not len(width) or php_intval(width) > 50:
						width = '50'
					fmt = '%' + width + 's'
					# Get how many existing scanf parameters
					count = expression.count(gsb) + 1
					# Destination
					dst = php_substr(line, d_start, d_finish - d_start + 1)
					dst = php_substr(dst, 1) if php_char(dst, 0) == '&' else '*(' + dst + ')'
					p1 = php_substr(line, 0, f_start)
					p2 = php_substr(line, f_finish + 1, d_start - f_finish - 1)
					p3 = php_substr(line, d_finish + 1)
					line = p1 + fmt + p2 + gsb + '(-' + str(count) + ')' + p3
					# Get the new expression, work backwards to include *scanf and any "!" operations
					expression = get_previous_token(php_substr(line, 0, scanf), ' \t!') if scanf else ''
					expression += get_next_token(php_substr(line, scanf), scn)
					working = php_explode(expression, line, 2)
					lines[l] = (working[0] + (lsr + '=' if count == 1 else '') + expression + ',' + dst + '=flt_atof(' + gsb + '(' + str(count) + '))'
						+ (',' + lsr if count == 1 else '') + (working[1] if len(working) > 1 else ''))
					modified.append(l)
				else:
					# Couldn't find end of scanf call, might be on the next line
					merge_next_line(lines, modified, l)
			else:
				# Couldn't find scanf, might be on the previous line
				merge_previous_line(lines, modified, l)
	else:
		process_unhandled(message)


def parse_format(format_):
	left = padding = width = signed = precision = specifier = ''
	mode = 1
	for char in format_:
		if char == '%':
			left = padding = width = signed = precision = specifier = ''
		elif char == '-':
			left += char
		elif char == '+':
			signed += char
		elif char == ' ':
			padding += '_' + char
		elif char == '0':
			if mode == 1:
				padding += char
			elif mode == 2:
				width += char
			elif mode == 3:
				precision += char
		elif char in '123456789*':
			if mode == 1:
				mode = 2
			if mode == 2:
				width += char
			elif mode == 3:
				precision += char
		elif char == '.':
			mode = 3
			precision += char
		elif char in 'EeFfGglh':
			mode = 3
			specifier += char
	return {'lft': left, 'pdd': padding, 'wdt': width, 'sgn': signed, 'prc': precision, 'spc': specifier}


def process_assignment(lines, message, modified, fn):
	if len(message.get('locations', [])) == 1:
		l, start, finish = get_token_extent(message.get('locations', [])[0])
		if l not in modified:
			line = lines[l]
			p1 = php_substr(line, 0, start)
			p2 = php_substr(line, start)
			token = get_next_token(p2)
			# Update a token
			if token != '':
				working = php_explode(token, p2, 2)
				p2 = working[0] + fn + '(' + token + ')' + (working[1] if len(working) > 1 else '')
				lines[l] = p1 + p2
				modified.append(l)
			else:
				# Can find anything? Might be on the next line.
				merge_next_line(lines, modified, l)
	else:
		process_unhandled(message)


def process_first_operand(lines, message, modified, fn):
	o, o_start, o_finish, p, p_start, p_finish, q, q_start, q_finish = _extents(message)
	# O is the operator, P is the left operand, Q is the right operand
	if o >= 0 and p >= 0 and q >= 0:
		if p not in modified:
			process_complex_operand(lines, modified, p, p_start, p_finish, fn)
	# O is the operator, P is the left or right operand
	elif o >= 0 and p >= 0:
		if o not in modified and p not in modified:
			# Have the left operand
			if p < o or p_start < o_start:
				process_complex_operand(lines, modified, p, p_start, p_finish, fn)
			# Have the right operand, need the left, expected to be simple
			elif p > o or p_start > o_start:
				process_simple_left_operand(lines, modified, o, o_start, fn)
			else:
				process_unhandled(message)
	# O is the operator, left operand is expected to be simple
	elif o >= 0:
		if o not in modified:
			process_simple_left_operand(lines, modified, o, o_start, fn)
	else:
		process_unhandled(message)


def process_second_operand(lines, message, modified, fn):
	o, o_start, o_finish, p, p_start, p_finish, q, q_start, q_finish = _extents(message)
	# O is the operator, P is the left operand, Q is the right operand
	if o >= 0 and p >= 0 and q >= 0:
		if q not in modified:
			process_complex_operand(lines, modified, q, q_start, q_finish, fn)
	# O is the operator, P is the left or right operand
	elif o >= 0 and p >= 0:
		if o not in modified and p not in modified:
			# Have the right operand
			if p > o or p_start > o_start:
				process_complex_operand(lines, modified, p, p_start, p_finish, fn)
			# Have the left operand, need the right, expected to be simple
			elif p < o or p_start < o_start:
				process_simple_right_operand(lines, modified, o, o_finish, fn)
			else:
				process_unhandled(message)
	# O is the operator, right operand is expected to be simple
	elif o >= 0:
		if o not in modified:
			process_simple_right_operand(lines, modified, o, o_finish, fn)
	else:
		process_unhandled(message)


def process_simple_left_operand(lines, modified, o, o_start, fn):
	line = lines[o]
	p1 = php_substr(line, 0, o_start)
	left = get_previous_token(p1)
	if left != '':
		working = split_previous_token(left, p1)
		lines[o] = working[0] + ('flt_atof("' + left + '")' if php_is_numeric(left) else fn + '(' + left + ')') + working[1] + php_substr(line, o_start)
		modified.append(o)
	else:
		# Can't find the left operand, might be on the previous line
		merge_previous_line(lines, modified, o)


def process_simple_right_operand(lines, modified, o, o_finish, fn):
	line = lines[o]
	p1 = php_substr(line, o_finish + 1)
	right = get_next_token(p1)
	if right != '':
		working = php_explode(right, p1, 2)
		lines[o] = php_substr(line, 0, o_finish + 1) + working[0] + ('flt_atof("' + right + '")' if php_is_numeric(right) else fn + '(' + right + ')') + (working[1] if len(working) > 1 else '')
		modified.append(o)
	else:
		# Can't find the right operand, might be on the next line
		merge_next_line(lines, modified, o)


def process_complex_operand(lines, modified, l, start, finish, fn):
	line = lines[l]
	lines[l] = php_substr(line, 0, start) + fn + '(' + php_substr(line, start, finish - start + 1) + ')' + php_substr(line, finish + 1)
	modified.append(l)


def process_non_gcc_extension(lines, substitutions, message, modified):
	if len(message.get('locations', [])) == 1:
		l, start, finish = get_token_extent(message.get('locations', [])[0])
		if l not in modified:
			line = lines[l]
			# Revise __fastcall__
			if '__fastcall__' in line:
				lines[l] = line.replace('__fastcall__', '__attribute__ ((fastcall))')
				modified.append(l)
				# Undo in post-processing
				substitutions.append((lines[l], line))
			# Change _Bool to __Bool
			elif '_Bool' in line:
				lines[l] = line.replace('_Bool', '__Bool')
				modified.append(l)
				# Undo in post-processing
				substitutions.append((lines[l], line))
			else:
				# Didn't find anything? Perhaps an extension to add or a declaration across multiple lines
				process_unhandled(message)
	else:
		process_unhandled(message)


def process_conflicting_types(lines, substitutions, message, modified):
	if len(message.get('locations', [])) == 1:
		l, start, finish = get_token_extent(message.get('locations', [])[0])
		if l not in modified:
			line = lines[l]
			if 'size_t' in line and 'long unsigned int' in message['message']:
				lines[l] = line.replace('size_t', 'long unsigned int')
				modified.append(l)
				# Undo in post-processing
				substitutions.append((lines[l], line))
			else:
				token = php_substr(line, start, finish - start + 1)
				# Ignore v* and non-standard ctype functions, anything else is unhandled
				if token not in ('vfprintf', 'vfscanf', 'vprintf', 'vscanf', 'vsnprintf', 'vsprintf', 'vsscanf', 'isascii', 'toascii'):
					process_unhandled(message)
	else:
		process_unhandled(message)


def process_unhandled(message):
	stderr('*** ERROR: unhandled message ***' + EOL + php_print_r(message))


def process_ignored(message):
	stderr('*** WARNING: ignored message ***' + EOL + php_print_r(message))


if __name__ == '__main__':
	main(sys.argv)
