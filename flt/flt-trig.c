/*
    Contents: "trig" C source code (c) 2023
  Repository: https://github.com/Russell-S-Harper/FLT
     Contact: russell.s.harper@gmail.com
*/
#include "flt-tmp.h"

static FLT flt_tmp_sin_alt(flt_tmp *pt);
static void flt_tmp_sin(flt_tmp *pt);
static FLT flt_tmp_cos_alt(flt_tmp *pt);
static void flt_tmp_cos(flt_tmp *pt);
static FLT flt_tmp_tan_alt(flt_tmp *pt);
static void flt_tmp_tan(flt_tmp *pt);
static FLT flt_tmp_asin_alt(flt_tmp *pt);
static void flt_tmp_asin(flt_tmp *pt);
static FLT flt_tmp_acos_alt(flt_tmp *pt);
static void flt_tmp_acos(flt_tmp *pt);
static FLT flt_tmp_atan_alt(flt_tmp *pt);
static void flt_tmp_atan(flt_tmp *pt);
static int flt_tmp_reduce_pi_2(flt_tmp *pt);
#ifdef	NO_PAYNE_HANEK
static void flt_tmp_fmod_2pi(flt_tmp *pt);
#else
static int flt_tmp_reduce_pi_2_large(flt_tmp *pt);
#endif	/* NO_PAYNE_HANEK */
static void flt_tmp_sin_kernel(flt_tmp *pt);
static void flt_tmp_cos_kernel(flt_tmp *pt);

FLT flt_sin(const FLT f) {
	FLT result;
	flt_tmp t;
	flt_to_tmp(&f, &t);
	if (t.c == E_NORMAL) {
		flt_tmp_sin(&t);
		tmp_to_flt(&t, &result);
	} else
		result = flt_tmp_sin_alt(&t);
	return result;
}

FLT flt_cos(const FLT f) {
	FLT result;
	flt_tmp t;
	flt_to_tmp(&f, &t);
	if (t.c == E_NORMAL) {
		flt_tmp_cos(&t);
		tmp_to_flt(&t, &result);
	} else
		result = flt_tmp_cos_alt(&t);
	return result;
}

FLT flt_tan(const FLT f) {
	FLT result;
	flt_tmp t;
	flt_to_tmp(&f, &t);
	if (t.c == E_NORMAL) {
		flt_tmp_tan(&t);
		tmp_to_flt(&t, &result);
	} else
		result = flt_tmp_tan_alt(&t);
	return result;
}

FLT flt_asin(const FLT f) {
	FLT result;
	flt_tmp t;
	flt_to_tmp(&f, &t);
	/* t.e < 0 is a quick check for |t| < 1, and !t.e && t.m == TMP_1 is a quick check for |t| = 1 */
	if (t.c == E_NORMAL && (t.e < 0 || (!t.e && t.m == TMP_1))) {
		flt_tmp_asin(&t);
		tmp_to_flt(&t, &result);
	} else
		result = flt_tmp_asin_alt(&t);
	return result;
}

FLT flt_acos(const FLT f) {
	FLT result;
	flt_tmp t;
	flt_to_tmp(&f, &t);
	/* t.e < 0 is a quick check for |t| < 1, and !t.e && t.m == TMP_1 is a quick check for |t| = 1 */
	if (t.c == E_NORMAL && (t.e < 0 || (!t.e && t.m == TMP_1))) {
		flt_tmp_acos(&t);
		tmp_to_flt(&t, &result);
	} else
		result = flt_tmp_acos_alt(&t);
	return result;
}

FLT flt_atan(const FLT f) {
	FLT result;
	flt_tmp t;
	flt_to_tmp(&f, &t);
	if (t.c == E_NORMAL) {
		flt_tmp_atan(&t);
		tmp_to_flt(&t, &result);
	} else
		result = flt_tmp_atan_alt(&t);
	return result;
}

FLT flt_atan2(const FLT y, const FLT x) {
	FLT result;
	flt_tmp t, u, v;
	int y_sign, x_sign;
	/* Note: mapping y -> t, x -> u */
	flt_to_tmp(&y, &t);
	flt_to_tmp(&x, &u);
	y_sign = t.s;
	x_sign = u.s;
	t.s = u.s = 0;
	if (t.c == E_NORMAL && u.c == E_NORMAL) {
		flt_tmp_invert(&u);
		flt_tmp_multiply(&t, &u);
		flt_tmp_atan(&t);
		if (y_sign) {
			if (x_sign) {
				/* x < 0, y < 0, atan2(y, x) = -PI + atan(y/x) */
				flt_tmp_initialize(&v, E_NORMAL, 1, TMP_PI_2, 1); /* -PI */
				flt_tmp_add(&t, &v);
			} else
				/* x > 0, y < 0, atan2(y, x) = -atan(y/x) */
				flt_tmp_negate(&t);
		} else if (x_sign) {
			/* x < 0, y > 0, atan2(y, x) = PI - atan(y/x) */
			flt_tmp_init_pi(&v);
			flt_tmp_negate(&t);
			flt_tmp_add(&t, &v);
		}
	} else if (t.c == E_ZERO && u.c == E_NORMAL) {
		/* Along X axis */
		if (x_sign)
			flt_tmp_init_pi(&t);
		else
			flt_tmp_init_0(&t);
	} else if (t.c == E_NORMAL && u.c == E_ZERO)
		/* Along Y axis */
		flt_tmp_initialize(&t, E_NORMAL, y_sign, TMP_PI_2, 0); /* +/-PI/2 */
	else
		flt_tmp_init_nan(&t);
	tmp_to_flt(&t, &result);
	return result;
}

/* Constrain the argument to +/- 2PI */
/* Convenience function to handle sin special cases */
static FLT flt_tmp_sin_alt(flt_tmp *pt) {
	switch (pt->c) {
		case E_INFINITE:
		case E_NAN:
			return FLT_NAN;
		case E_ZERO:
			return pt->s? FLT_NEG_0: FLT_POS_0;
	}
}

static void flt_tmp_sin(flt_tmp *pt) {
	int sign, quadrant;
	/* sin(-t) = -sin(t) */
	sign = pt->s;
	pt->s = 0;
	quadrant = flt_tmp_reduce_pi_2(pt);
	/* sin(r + k*PI/2) is sin(r), cos(r), -sin(r), or -cos(r) for k mod 4 = 0, 1, 2, or 3 */
	if (quadrant & 1)
		flt_tmp_cos_kernel(pt);
	else
		flt_tmp_sin_kernel(pt);
	if (quadrant & 2)
		sign ^= 1;
	pt->s ^= sign;
}

/* Convenience function to handle cos special cases */
static FLT flt_tmp_cos_alt(flt_tmp *pt) {
	switch (pt->c) {
		case E_INFINITE:
		case E_NAN:
			return FLT_NAN;
		case E_ZERO:
			return FLT_POS_1;
	}
}

static void flt_tmp_cos(flt_tmp *pt) {
	int quadrant;
	/* cos(-t) = cos(t) */
	pt->s = 0;
	quadrant = flt_tmp_reduce_pi_2(pt);
	/* cos(r + k*PI/2) is cos(r), -sin(r), -cos(r), or sin(r) for k mod 4 = 0, 1, 2, or 3 */
	if (quadrant & 1)
		flt_tmp_sin_kernel(pt);
	else
		flt_tmp_cos_kernel(pt);
	if (quadrant == 1 || quadrant == 2)
		flt_tmp_negate(pt);
}

/* Convenience function to handle tan special cases */
static FLT flt_tmp_tan_alt(flt_tmp *pt) {
	switch (pt->c) {
		case E_INFINITE:
		case E_NAN:
			return FLT_NAN;
		case E_ZERO:
			return pt->s? FLT_NEG_0: FLT_POS_0;
	}
}

static void flt_tmp_tan(flt_tmp *pt) {
	flt_tmp u;
	int sign, quadrant;
	/* tan(-t) = -tan(t) */
	sign = pt->s;
	pt->s = 0;
	quadrant = flt_tmp_reduce_pi_2(pt);
	flt_tmp_copy(&u, pt);
	flt_tmp_sin_kernel(pt);
	flt_tmp_cos_kernel(&u);
	/* tan(r + k*PI/2) is sin(r)/cos(r) for even k, and -cos(r)/sin(r) for odd k, so near
	   odd multiples of PI/2 the division is by the accurately computed small sin(r) */
	if (quadrant & 1) {
		flt_tmp_divide(&u, pt);
		flt_tmp_copy(pt, &u);
		sign ^= 1;
	} else
		flt_tmp_divide(pt, &u);
	pt->s ^= sign;
}

/* For t >= 0, find the nearest multiple k of PI/2 and set t to r = t - k*PI/2, so |r| <= PI/4
   (slightly more due to rounding in k), returning k mod 4. Uses Cody-Waite reduction with
   PI/2 = C1 + C2 + C3, where C1 and C2 have 18 significant bits so k*C1 and k*C2 are exact for
   k < 2^13, and t - k*C1 is exact. For t >= 8192, uses Payne-Hanek reduction instead, or if built
   with -DNO_PAYNE_HANEK to save space, first reduces t modulo 2*PI, which is less accurate. */
static int flt_tmp_reduce_pi_2(flt_tmp *pt) {
	flt_tmp k, u, v;
	int n;
	if (pt->c != E_NORMAL)
		return 0;
	/* Large arguments */
	if (pt->e >= 13)
#ifdef	NO_PAYNE_HANEK
		flt_tmp_fmod_2pi(pt);
#else
		return flt_tmp_reduce_pi_2_large(pt);
#endif	/* NO_PAYNE_HANEK */
	/* k = floor(t*2/PI + 1/2) */
	flt_tmp_initialize(&k, E_NORMAL, 0, 0x517CC1B7, -1);	/* 2/PI */
	flt_tmp_multiply(&k, pt);
	flt_tmp_initialize(&u, E_NORMAL, 0, TMP_1, -1);		/* 1/2 */
	flt_tmp_add(&k, &u);
	flt_tmp_modf(&k, &u);
	if (u.c != E_NORMAL)
		return 0;	/* k = 0, so r = t */
	n = (int)(u.m >> (TMP_1_BITS - u.e));
	/* r = ((t - k*C1) - k*C2) - k*C3 */
	flt_tmp_initialize(&v, E_NORMAL, 1, 0x6487E000, 0);	/* -C1 */
	flt_tmp_multiply(&v, &u);
	flt_tmp_add(pt, &v);
	flt_tmp_initialize(&v, E_NORMAL, 1, 0x6A888000, -19);	/* -C2 */
	flt_tmp_multiply(&v, &u);
	flt_tmp_add(pt, &v);
	flt_tmp_initialize(&v, E_NORMAL, 1, 0x5A308D31, -39);	/* -C3 */
	flt_tmp_multiply(&v, &u);
	flt_tmp_add(pt, &v);
	return n & 3;
}

#ifdef	NO_PAYNE_HANEK
/* t mod 2*PI, with an absolute error of about |t|*2^-30 */
static void flt_tmp_fmod_2pi(flt_tmp *pt) {
	flt_tmp u, v;
	int sign;
	sign = pt->s;
	pt->s = 0;
	flt_tmp_initialize(&u, E_NORMAL, 0, TMP_PI_2, 2); /* 4*PI/2 = 2*PI */
	flt_tmp_copy(&v, &u);
	flt_tmp_invert(&u);
	flt_tmp_multiply(pt, &u);
	flt_tmp_modf(pt, &u);
	flt_tmp_multiply(pt, &v);
	pt->s = sign;
}
#else
/* Add the 32-bit value v to the big-endian array of 16-bit limbs at index k, i.e. the low half
   at k and the high half at k - 1, propagating any carry towards index 0 */
static void flt_add_limbs(uint16_t *p, int k, uint32_t v) {
	uint32_t sum;
	for (; k >= 0 && v; --k) {
		sum = (uint32_t)p[k] + (v & TMP_L_MASK);
		p[k] = (uint16_t)sum;
		v = (v >> TMP_U_SHFT) + (sum >> TMP_U_SHFT);
	}
}

/* Payne-Hanek reduction for t >= 8192: as flt_tmp_reduce_pi_2, but t = M*2^E exactly, with M the
   31-bit mantissa, is multiplied by a window of the bits of 2/PI using multi-precision integer
   arithmetic, so the result is accurate for any t. Bits of 2/PI before the window only add
   multiples of 4 to t*2/PI, and bits after it contribute less than 2^-80. */
#define	TWO_PI_LIMBS	(14)
#define	WINDOW_LIMBS	(8)
#define	PRODUCT_LIMBS	((WINDOW_LIMBS) + 2)
static int flt_tmp_reduce_pi_2_large(flt_tmp *pt) {
	/* 2/PI = sum of two_pi[i]*2^(-16*(i + 1)) */
	static uint16_t two_pi[TWO_PI_LIMBS] = {
		0xA2F9, 0x836E, 0x4E44, 0x1529, 0xFC27, 0x57D1, 0xF534,
		0xDDC0, 0xDB62, 0x9599, 0x3C43, 0x9041, 0xFE51, 0x63AB
	};
	uint16_t p[PRODUCT_LIMBS], m0, m1, low, sticky;
	uint32_t m;
	flt_tmp u;
	int exponent, first, shift, zeros, i, k, n;
	bool negative;
	/* t = M*2^E, with E = t.e - 30 */
	exponent = pt->e - TMP_1_BITS;
	/* Skip limbs of 2/PI whose products with M are multiples of 4 */
	first = (exponent >= 18)? (exponent - 18) / 16 + 1: 0;
	if (first + WINDOW_LIMBS > TWO_PI_LIMBS) {
		/* Beyond any FLT, should not happen */
		flt_tmp_init_0(pt);
		return 0;
	}
	/* p = M*window, with M = m1*2^16 + m0 */
	m0 = (uint16_t)(pt->m & TMP_L_MASK);
	m1 = (uint16_t)(pt->m >> TMP_U_SHFT);
	for (i = 0; i < PRODUCT_LIMBS; ++i)
		p[i] = 0;
	for (i = WINDOW_LIMBS - 1; i >= 0; --i) {
		flt_add_limbs(p, i + 2, (uint32_t)m0 * two_pi[first + i]);
		flt_add_limbs(p, i + 1, (uint32_t)m1 * two_pi[first + i]);
	}
	/* t*2/PI = p*2^-s, with s = 16*(first + 8) - E, so shift p left by 158 - s bits to put the
	   two bits of the integer part mod 4 at the top of p[0], followed by the fraction */
	shift = 16 * PRODUCT_LIMBS - 2 - (16 * (first + WINDOW_LIMBS) - exponent);
	while (shift >= 16) {
		for (i = 0; i < PRODUCT_LIMBS - 1; ++i)
			p[i] = p[i + 1];
		p[PRODUCT_LIMBS - 1] = 0;
		shift -= 16;
	}
	if (shift) {
		for (i = 0; i < PRODUCT_LIMBS - 1; ++i)
			p[i] = (p[i] << shift) | (p[i + 1] >> (16 - shift));
		p[PRODUCT_LIMBS - 1] <<= shift;
	}
	n = p[0] >> 14;
	p[0] &= 0x3FFF;
	/* If the fraction f >= 1/2, use f - 1 and the next quadrant, so |f| <= 1/2 */
	negative = (p[0] & 0x2000) != 0;
	if (negative) {
		++n;
		/* |f - 1| = 1 - f, the two's complement of the fraction bits */
		for (i = PRODUCT_LIMBS - 1; i >= 0 && !p[i]; --i)
			;
		if (i >= 0) {
			p[i] = (uint16_t)(-p[i]);
			while (--i >= 0)
				p[i] = (uint16_t)~p[i];
		}
		p[0] &= 0x3FFF;
	}
	/* Find the leading nonzero limb of |f|; bit b of p[k] has weight 2^(b - 14 - 16*k) */
	for (i = 0; i < PRODUCT_LIMBS && !p[i]; ++i)
		;
	if (i == PRODUCT_LIMBS) {
		flt_tmp_init_0(pt);
		return n & 3;
	}
	/* Gather 48 bits from limbs i to i + 2, with a sticky bit for any limbs beyond */
	m = ((uint32_t)p[i] << TMP_U_SHFT) | ((i + 1 < PRODUCT_LIMBS)? p[i + 1]: 0);
	low = (i + 2 < PRODUCT_LIMBS)? p[i + 2]: 0;
	for (sticky = 0, k = i + 3; k < PRODUCT_LIMBS; ++k)
		sticky |= p[k];
	/* Normalize so bit 31 of m is the leading one */
	for (zeros = 0; !(m & 0x80000000UL); ++zeros) {
		m = (m << 1) | (low >> 15);
		low <<= 1;
	}
	/* flt_tmp has a 31-bit mantissa, so shift right once, keeping a sticky bit */
	m = (m >> 1) | (m & 1) | ((low || sticky)? 1: 0);
	/* The leading one was bit 15 - zeros of p[i] */
	flt_tmp_initialize(pt, E_NORMAL, negative, m, 1 - zeros - 16 * i);
	/* r = f*PI/2 */
	flt_tmp_initialize(&u, E_NORMAL, 0, TMP_PI_2, 0);
	flt_tmp_multiply(pt, &u);
	return n & 3;
}
#endif	/* NO_PAYNE_HANEK */

/* sin(r) = r*(1 - r^2/3! + r^4/5! - ... - r^10/11!) for |r| <= PI/4 */
static void flt_tmp_sin_kernel(flt_tmp *pt) {
	static int s[] = {1, 0, 1, 0, 1, 0};
	static uint32_t m[] = {0x6B9915A0, 0x5C778E95, 0x68068068, 0x44444444, 0x55555555, 0x40000000};
	static int e[] = {-26, -19, -13, -7, -3, 0};
	flt_tmp u;
	if (pt->c != E_NORMAL)
		return;
	flt_tmp_copy(&u, pt);
	flt_tmp_multiply(&u, &u);	/* r^2 */
	flt_tmp_evaluate(&u, sizeof(s) / sizeof(int), s, m, e);
	flt_tmp_multiply(pt, &u);	/* r*P(r^2) */
}

/* cos(r) = 1 - r^2/2! + r^4/4! - ... + r^12/12! for |r| <= PI/4 */
static void flt_tmp_cos_kernel(flt_tmp *pt) {
	static int s[] = {0, 1, 0, 1, 0, 1, 0};
	static uint32_t m[] = {0x47BB63C0, 0x49F93EDE, 0x68068068, 0x5B05B05B, 0x55555555, 0x40000000,
				0x40000000};
	static int e[] = {-29, -22, -16, -10, -5, -1, 0};
	if (pt->c != E_NORMAL) {
		flt_tmp_init_1(pt);
		return;
	}
	flt_tmp_multiply(pt, pt);	/* r^2 */
	flt_tmp_evaluate(pt, sizeof(s) / sizeof(int), s, m, e);
}

/* Convenience function to handle asin special cases */
static FLT flt_tmp_asin_alt(flt_tmp *pt) {
	switch (pt->c) {
		case E_INFINITE:
		case E_NAN:
		case E_NORMAL:
			return FLT_NAN;
		case E_ZERO:
			return pt->s? FLT_NEG_0: FLT_POS_0;
	}
}

static void flt_tmp_asin(flt_tmp *pt) {
	flt_tmp u, v;
	int sign;
	/* asin(-t) = -asin(t) */
	sign = pt->s;
	pt->s = 0;
	/* asin(t) = atan(t/sqrt(1 - t^2)) */
	flt_tmp_copy(&v, pt);
	flt_tmp_multiply(&v, pt);
	flt_tmp_negate(&v);
	flt_tmp_init_1(&u);
	flt_tmp_add(&u, &v);
	flt_tmp_sqrt_ext(&u);
	flt_tmp_invert(&u);
	flt_tmp_multiply(pt, &u);
	flt_tmp_atan(pt);
	/* Update the sign */
	pt->s ^= sign;
}

/* Convenience function to handle acos special cases */
static FLT flt_tmp_acos_alt(flt_tmp *pt) {
	switch (pt->c) {
		case E_INFINITE:
		case E_NAN:
		case E_NORMAL:
			return FLT_NAN;
		case E_ZERO:
			return FLT_POS_PI_2;
	}
}

static void flt_tmp_acos(flt_tmp *pt) {
	flt_tmp u, v;
	int sign;
	/* acos(-t) = PI - acos(t) */
	sign = pt->s;
	pt->s = 0;
	/* acos(t) = atan(sqrt(1 - t^2)/t), using 1 - t^2 = (1 - t)*(1 + t), where both factors are
	   exact, to avoid cancellation for t near 1 */
	flt_tmp_copy(&v, pt);
	flt_tmp_negate(&v);
	flt_tmp_init_1(&u);
	flt_tmp_add(&u, &v);		/* 1 - t */
	flt_tmp_init_1(&v);
	flt_tmp_add(&v, pt);		/* 1 + t */
	flt_tmp_multiply(&u, &v);	/* (1 - t)*(1 + t) */
	flt_tmp_sqrt_ext(&u);
	flt_tmp_invert(pt);
	flt_tmp_multiply(pt, &u);
	flt_tmp_atan(pt);
	if (sign) {
		flt_tmp_negate(pt);
		flt_tmp_init_pi(&u);
		flt_tmp_add(pt, &u);
	}
}

/* Convenience function to handle atan special cases */
static FLT flt_tmp_atan_alt(flt_tmp *pt) {
	switch (pt->c) {
		case E_INFINITE:
			return pt->s? FLT_NEG_PI_2: FLT_POS_PI_2;
		case E_NAN:
			return FLT_NAN;
		case E_ZERO:
			return pt->s? FLT_NEG_0: FLT_POS_0;
	}
}

static void flt_tmp_atan(flt_tmp *pt) {
	/* These correspond to the nonic polynomial:
		-0.0235777996395556t^9 + 0.0949127184056167t^8 - 0.102028435265945t^7 - 0.092973145710523t^6
		+ 0.258007688741545t^5 - 0.0185360732062851t^4 - 0.33014442415698t^3 - 0.00027111511805923t^2
		+ 1.00000874908591t - 0.00000003401048775942
	*/
	static int s[] = {1, 0, 1, 1, 0, 1, 1, 1, 0, 1};
	static uint32_t m[] = {0x60931D66, 0x6130CCB6, 0x687A2463, 0x5F345A31, 0x420CCAB9,
				0x4BEC7B43, 0x54845851, 0x47123A43, 0x400024B2, 0x490976A0};
	static int e[] = {-6, -4, -4, -4, -2, -6, -2, -12, 0, -25};
	/* For |t| < 1/4, use the series atan(t) = t*(1 - t^2/3 + t^4/5 - ... - t^14/15), since the
	   polynomial above has an absolute error of about 3.4e-8 near zero, which is large relative
	   to the result for small t */
	static int qs[] = {1, 0, 1, 0, 1, 0, 1, 0};
	static uint32_t qm[] = {0x44444444, 0x4EC4EC4F, 0x5D1745D1, 0x71C71C72, 0x49249249,
				0x66666666, 0x55555555, 0x40000000};
	static int qe[] = {-4, -4, -4, -4, -3, -3, -2, 0};
	flt_tmp u;
	int sign;
	bool inverted;
	/* atan(0) = 0, e.g. from acos(1) */
	if (pt->c == E_ZERO)
		return;
	/* atan(-t) = -atan(t) */
	sign = pt->s;
	pt->s = 0;
	/* If greater than one, use the identity atan(t) = PI/2 - atan(1/t) */
	flt_tmp_init_1(&u);
	inverted = !flt_tmp_compare(pt, &u, E_LESS_THAN_OR_EQUAL_TO);
	if (inverted)
		flt_tmp_invert(pt);
	/* Approximate using the series for small t */
	if (pt->e < -2) {
		flt_tmp_copy(&u, pt);
		flt_tmp_multiply(&u, &u);	/* t^2 */
		flt_tmp_evaluate(&u, sizeof(qs) / sizeof(int), qs, qm, qe);
		flt_tmp_multiply(pt, &u);	/* t*Q(t^2) */
	}
	/* Otherwise approximate using the polynomial */
	else
		flt_tmp_evaluate(pt, sizeof(s) / sizeof(int), s, m, e);
	/* Complete the identity for t > 1 */
	if (inverted) {
		flt_tmp_negate(pt);
		flt_tmp_initialize(&u, E_NORMAL, 0, TMP_PI_2, 0); /* PI/2 */
		flt_tmp_add(pt, &u);
	}
	/* Restore sign */
	pt->s = sign;
}
