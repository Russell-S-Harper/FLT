/*
    Contents: "exp" C source code (c) 2023
  Repository: https://github.com/Russell-S-Harper/FLT
     Contact: russell.s.harper@gmail.com
*/
#include <stdlib.h>

#include "flt-tmp.h"

FLT flt_exp2(const FLT f) {
	FLT result;
	flt_tmp t;
	flt_to_tmp(&f, &t);
	if (t.c == E_NORMAL) {
		flt_tmp_exp2(&t);
		tmp_to_flt(&t, &result);
	} else
		result = flt_tmp_exp2_alt(&t);
	return result;
}

FLT flt_exp(const FLT f) {
	FLT result;
	flt_tmp t, u;
	flt_to_tmp(&f, &t);
	if (t.c == E_NORMAL) {
		flt_tmp_init_1_log2(&u);
		flt_tmp_multiply(&t, &u);
		flt_tmp_exp2(&t);
		tmp_to_flt(&t, &result);
	} else
		result = flt_tmp_exp2_alt(&t);
	return result;
}

FLT flt_exp10(const FLT f) {
	FLT result;
	flt_tmp t, u;
	flt_to_tmp(&f, &t);
	if (t.c == E_NORMAL) {
		flt_tmp_initialize(&u, E_NORMAL, 0, 0x6A4D3C26, 1);	/* log(10)/log(2) = 3.32192809488736 */
		flt_tmp_multiply(&t, &u);
		flt_tmp_exp2(&t);
		tmp_to_flt(&t, &result);
	} else
		result = flt_tmp_exp2_alt(&t);
	return result;
}

/* Convenience function to handle exp2 special cases, also used by pow */
FLT flt_tmp_exp2_alt(flt_tmp *pt) {
	switch (pt->c) {
		case E_INFINITE:
			return pt->s? FLT_POS_0: FLT_POS_INF;
		case E_NAN:
			return FLT_NAN;
		case E_ZERO:
			return FLT_POS_1;
	}
}

void flt_tmp_exp2(flt_tmp *pt) {
	/* For 0 <= f < 1, these correspond to the nonic polynomial:
		0.000000144360542059603f^9 + 0.00000122543338317031f^8 + 0.0000153695428711398f^7 + 0.000153950300530033f^6
		+ 0.00133339401261095f^5 + 0.00961811864064829f^4 + 0.0555041103199557f^3 + 0.240226506825339f^2
		+ 0.693147180564118f + 0.999999999999985
	*/
	static int s0[] = {0, 0, 0, 0, 0, 0, 0, 0, 0, 0};
	static uint32_t m0[] = {0x4D80C306, 0x523CC903, 0x4076EBC6, 0x50B6DC0C, 0x5762A3AD,
				0x4ECAA820, 0x71AC2394, 0x7AFEF7FC, 0x58B90BFB, 0x7FFFFFFF};
	static int e0[] = {-23, -20, -16, -13, -10, -7, -5, -3, -1, -1};
	flt_tmp u, n;
	int exponent;
	/* Input is expected to be normal */
	if (pt->c != E_NORMAL)
		exit(EXIT_FAILURE);
	/* Handle out of range */
	flt_tmp_initialize(&u, E_NORMAL, 0, 0x4A800000, 7);	/* 149.0 */
	flt_tmp_copy(&n, pt);
	n.s = 0;
	if (flt_tmp_compare(&n, &u, E_GREATER_THAN)) {
		flt_tmp_initialize(pt, pt->s? E_ZERO: E_INFINITE, 0, 0, 0);
		return;
	}
	/* Split t = n + f, with n an integer and 0 <= f < 1, then 2^t = 2^n * 2^f;
	   scaling by 2^n is exact, avoiding error amplification from repeated squaring */
	flt_tmp_modf(pt, &n);
	exponent = (n.c == E_NORMAL)? (int)(n.m >> (TMP_1_BITS - n.e)): 0;
	if (n.s)
		exponent = -exponent;
	/* For negative t, modf gives -1 < f < 0, so use f + 1 and n - 1 */
	if (pt->c == E_NORMAL && pt->s) {
		flt_tmp_init_1(&u);
		flt_tmp_add(pt, &u);
		--exponent;
	}
	/* Polynomial for 0 < f < 1, or 2^0 = 1 if no fraction */
	if (pt->c == E_NORMAL)
		flt_tmp_evaluate(pt, sizeof(s0) / sizeof(int), s0, m0, e0);
	else
		flt_tmp_init_1(pt);
	pt->e += exponent;
}
