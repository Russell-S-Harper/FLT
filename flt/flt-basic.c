/*
    Contents: "basic" C source code (c) 2023
  Repository: https://github.com/Russell-S-Harper/FLT
     Contact: russell.s.harper@gmail.com
*/
#include "flt-tmp.h"

#define uint_multiply(a, b)	((uint32_t)(a) * (uint32_t)(b))

FLT flt_add(const FLT f, const FLT g) {
	FLT result;
	flt_tmp t, u;
	flt_to_tmp(&f, &t);
	flt_to_tmp(&g, &u);
	flt_tmp_add(&t, &u);
	tmp_to_flt(&t, &result);
	return result;
}

FLT flt_subtract(const FLT f, const FLT g) {
	FLT result;
	flt_tmp t, u;
	flt_to_tmp(&f, &t);
	flt_to_tmp(&g, &u);
	flt_tmp_negate(&u);
	flt_tmp_add(&t, &u);
	tmp_to_flt(&t, &result);
	return result;
}

FLT flt_multiply(const FLT f, const FLT g) {
	FLT result;
	flt_tmp t, u;
	flt_to_tmp(&f, &t);
	flt_to_tmp(&g, &u);
	flt_tmp_multiply(&t, &u);
	tmp_to_flt(&t, &result);
	return result;
}

FLT flt_divide(const FLT f, const FLT g) {
	FLT result;
	flt_tmp t, u;
	flt_to_tmp(&f, &t);
	flt_to_tmp(&g, &u);
	flt_tmp_divide(&t, &u);
	tmp_to_flt(&t, &result);
	return result;
}

FLT flt_add_into(FLT *pf, const FLT g) {
	flt_tmp t, u;
	if (!pf)
		return FLT_NAN;
	flt_to_tmp(pf, &t);
	flt_to_tmp(&g, &u);
	flt_tmp_add(&t, &u);
	tmp_to_flt(&t, pf);
	return *pf;
}

FLT flt_subtract_into(FLT *pf, const FLT g) {
	flt_tmp t, u;
	if (!pf)
		return FLT_NAN;
	flt_to_tmp(pf, &t);
	flt_to_tmp(&g, &u);
	flt_tmp_negate(&u);
	flt_tmp_add(&t, &u);
	tmp_to_flt(&t, pf);
	return *pf;
}

FLT flt_multiply_into(FLT *pf, const FLT g) {
	flt_tmp t, u;
	if (!pf)
		return FLT_NAN;
	flt_to_tmp(pf, &t);
	flt_to_tmp(&g, &u);
	flt_tmp_multiply(&t, &u);
	tmp_to_flt(&t, pf);
	return *pf;
}

FLT flt_divide_into(FLT *pf, const FLT g) {
	flt_tmp t, u;
	if (!pf)
		return FLT_NAN;
	flt_to_tmp(pf, &t);
	flt_to_tmp(&g, &u);
	flt_tmp_divide(&t, &u);
	tmp_to_flt(&t, pf);
	return *pf;
}

FLT flt_pre_increment(FLT *pf) {
	return flt_add_into(pf, FLT_POS_1);
}

FLT flt_post_increment(FLT *pf) {
	FLT g;
	if (!pf)
		return FLT_NAN;
	g = *pf;
	flt_add_into(pf, FLT_POS_1);
	return g;
}

FLT flt_pre_decrement(FLT *pf) {
	return flt_add_into(pf, FLT_NEG_1);
}

FLT flt_post_decrement(FLT *pf) {
	FLT g;
	if (!pf)
		return FLT_NAN;
	g = *pf;
	flt_add_into(pf, FLT_NEG_1);
	return g;
}

FLT flt_negated(const FLT f) {
	/* This seems wasteful given what little flt_tmp_negate does but we'll do it this way for consistency! */
	FLT result;
	flt_tmp t;
	flt_to_tmp(&f, &t);
	flt_tmp_negate(&t);
	tmp_to_flt(&t, &result);
	return result;
}

FLT flt_inverted(const FLT f) {
	FLT result;
	flt_tmp t;
	flt_to_tmp(&f, &t);
	flt_tmp_invert(&t);
	tmp_to_flt(&t, &result);
	return result;
}

void flt_tmp_normalize(flt_tmp *pt) {
	if (pt->c == E_NORMAL) {
		if (pt->m) {
			while (pt->m < TMP_1) {
				pt->m <<= 1;
				pt->e -= 1;
			}
			while (pt->m >= TMP_2) {
				pt->m = (pt->m >> 1) | (pt->m & 1);	/* Keep a sticky bit */
				++pt->e;
			}
		} else
			pt->c = E_ZERO;
	}
}

void flt_tmp_add(flt_tmp *pt, const flt_tmp *pu) {
	uint32_t am, bm, sticky;
	int ae, be;
	if (pt->c == E_NORMAL && pu->c == E_NORMAL) {
		/* Extract the mantissas and exponents */
		am = pt->m;
		ae = pt->e;
		bm = pu->m;
		be = pu->e;
		/* Align the quantities, keeping a sticky bit for any bits shifted out */
		sticky = 0;
		if (ae > be) {
			while (bm && ae > be) {
				sticky |= bm & 1;
				bm >>= 1;
				++be;
			}
			bm |= sticky;
		} else {
			while (am && be > ae) {
				sticky |= am & 1;
				am >>= 1;
				++ae;
			}
			am |= sticky;
			ae = be;
		}
		/* Check if adding or subtracting */
		if (pt->s == pu->s) {
			/* Adding */
			pt->m = am + bm;
			pt->e = ae;
			flt_tmp_normalize(pt);
		} else {
			/* Subtracting */
			if (am >= bm)
				pt->m = am - bm;
			else {
				pt->m = bm - am;
				pt->s = pu->s;
			}
			/* Confirm non-zero result */
			if (pt->m) {
				pt->e = ae;
				flt_tmp_normalize(pt);
			} else {
				pt->c = E_ZERO;
				pt->s = 0;
			}
		}
	} else {
		switch (pt->c) {
			case E_INFINITE:
				switch (pu->c) {
					case E_INFINITE:
						if (pt->s != pu->s)
							pt->c = E_NAN;
						break;
					case E_NAN:
						pt->c = pu->c;
						break;
				}
				break;
			case E_NORMAL:
				switch (pu->c) {
					case E_INFINITE:
						pt->s = pu->s;
					case E_NAN:
						pt->c = pu->c;
						break;
				}
				break;
			case E_ZERO:
				switch (pu->c) {
					case E_INFINITE:
						pt->s = pu->s;
					case E_NAN:
						pt->c = pu->c;
						break;
					case E_NORMAL:
						/* 0 + u = u, copy u to t */
						flt_tmp_copy(pt, pu);
						break;
					case E_ZERO:
						pt->s &= pu->s;
						break;
				}
				break;
		}
	}
}

void flt_tmp_multiply(flt_tmp *pt, const flt_tmp *pu) {
	flt_tmp v;
	uint16_t a1, a2, b1, b2;
	uint32_t hi, lo, p, q;
	/* Handle a common case: t^2 = t * t */
	if (pu == pt) {
		flt_tmp_copy(&v, pu);
		pu = &v;
	}
	if (pt->c == E_NORMAL && pu->c == E_NORMAL) {
		/* Multiply */
		pt->s ^= pu->s;
		pt->e += pu->e;
		a1 = pt->m >> TMP_U_SHFT;
		a2 = pt->m & TMP_L_MASK;
		b1 = pu->m >> TMP_U_SHFT;
		b2 = pu->m & TMP_L_MASK;
		/* Form the exact 62-bit product hi:lo from the four partial products */
		hi = uint_multiply(a1, b1);
		lo = uint_multiply(a2, b2);
		p = uint_multiply(a1, b2);
		q = lo + (p << TMP_U_SHFT);
		hi += (p >> TMP_U_SHFT) + (q < lo);
		lo = q;
		p = uint_multiply(a2, b1);
		q = lo + (p << TMP_U_SHFT);
		hi += (p >> TMP_U_SHFT) + (q < lo);
		lo = q;
		/* Keep the upper bits, with a sticky bit for any lower bits */
		pt->m = (hi << 2) | (lo >> TMP_1_BITS) | ((lo & (TMP_1 - 1))? 1: 0);
		flt_tmp_normalize(pt);
	} else {
		switch (pt->c) {
			case E_INFINITE:
				switch (pu->c) {
					case E_INFINITE:
					case E_NORMAL:
						pt->s ^= pu->s;
						break;
					case E_NAN:
					case E_ZERO:
						pt->c = E_NAN;
						break;
				}
				break;
			case E_NORMAL:
				switch (pu->c) {
					case E_INFINITE:
						pt->s ^= pu->s;
					case E_NAN:
					case E_ZERO:
						pt->c = pu->c;
						break;
				}
				break;
			case E_ZERO:
				switch (pu->c) {
					case E_INFINITE:
					case E_NAN:
						pt->c = E_NAN;
						break;
					case E_ZERO:
						pt->s ^= pu->s;
						break;
				}
				break;
		}
	}
}

void flt_tmp_negate(flt_tmp *pt) { pt->s ^= 1; }

void flt_tmp_invert(flt_tmp *pt) {
	flt_tmp u;
	flt_tmp_init_1(&u);
	flt_tmp_divide(&u, pt);
	flt_tmp_copy(pt, &u);
}

void flt_tmp_divide(flt_tmp *pt, const flt_tmp *pu) {
	uint32_t remainder, divisor, quotient;
	int i;
	if (pt->c == E_NORMAL && pu->c == E_NORMAL) {
		pt->s ^= pu->s;
		pt->e -= pu->e;
		remainder = pt->m;
		divisor = pu->m;
		/* Ensure the quotient is in [1, 2) */
		if (remainder < divisor) {
			remainder <<= 1;
			--pt->e;
		}
		/* Standard binary long division, one quotient bit per step */
		for (i = 0, quotient = 0; i <= TMP_1_BITS; ++i) {
			quotient <<= 1;
			if (remainder >= divisor) {
				quotient |= 1;
				remainder -= divisor;
			}
			remainder <<= 1;
		}
		/* Sticky bit if inexact */
		pt->m = quotient | (remainder? 1: 0);
	} else {
		switch (pt->c) {
			case E_INFINITE:
				switch (pu->c) {
					case E_INFINITE:
					case E_NAN:
						pt->c = E_NAN;
						break;
					case E_NORMAL:
					case E_ZERO:
						pt->s ^= pu->s;
						break;
				}
				break;
			case E_NORMAL:
				switch (pu->c) {
					case E_INFINITE:
						pt->c = E_ZERO;
						pt->s ^= pu->s;
						break;
					case E_NAN:
						pt->c = E_NAN;
						break;
					case E_ZERO:
						pt->c = E_INFINITE;
						pt->s ^= pu->s;
						break;
				}
				break;
			case E_ZERO:
				switch (pu->c) {
					case E_ZERO:
					case E_NAN:
						pt->c = E_NAN;
						break;
					case E_INFINITE:
					case E_NORMAL:
						pt->s ^= pu->s;
						break;
				}
				break;
		}
	}
}
