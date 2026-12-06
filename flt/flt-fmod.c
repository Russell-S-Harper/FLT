/*
    Contents: "fmod" C source code (c) 2023
  Repository: https://github.com/Russell-S-Harper/FLT
     Contact: russell.s.harper@gmail.com
*/
#include "flt-tmp.h"

FLT flt_fmod(const FLT f, const FLT g) {
	FLT result;
	flt_tmp t, u;
	uint32_t remainder;
	int sign, i;
	flt_to_tmp(&f, &t);
	flt_to_tmp(&g, &u);
	/* The sign of t "decides" the sign of the result */
	sign = t.s;
	t.s = u.s = 0;
	if (t.c == E_NORMAL && u.c == E_NORMAL &&
		flt_tmp_compare(&t, &u, E_GREATER_THAN_OR_EQUAL_TO)) {
		/* Exact remainder by binary long division: subtract u from t at each
		   exponent from t.e down to u.e, keeping only the remainder */
		remainder = t.m;
		for (i = t.e - u.e; ; --i) {
			if (remainder >= u.m)
				remainder -= u.m;
			if (!i)
				break;
			remainder <<= 1;
		}
		/* The remainder is exact, at the scale of u */
		if (remainder) {
			t.m = remainder;
			t.e = u.e;
			flt_tmp_normalize(&t);
		} else
			t.c = E_ZERO;
		t.s = sign;
		tmp_to_flt(&t, &result);
	} else {
		/* Default to NaN */
		result = FLT_NAN;
		switch (t.c) {
			case E_ZERO:
			case E_NORMAL:
				switch (u.c) {
					case E_INFINITE:
					case E_NORMAL:
						result = f;
						break;
				}
				break;
		}
	}
	return result;
}
