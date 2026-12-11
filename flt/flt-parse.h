/*
    Contents: "parse" C header file (c) 2023
  Repository: https://github.com/Russell-S-Harper/FLT
     Contact: russell.s.harper@gmail.com
*/
#ifndef	_FLT_TDF
#define	_FLT_TDF
/* Unnamed bit-fields, so that an integer cannot initialize any part of an FLT, and gcc reports it */
typedef struct {short : 16, : 16;} FLT;
#endif	/* _FLT_TDF */

/* To prevent inclusion of <math.h> and <float.h> */
#define	_MATH_H
#define	_FLOAT_H
