/*
    Contents: "flops" C source code (c) 2023
  Repository: https://github.com/Russell-S-Harper/FLT
     Contact: russell.s.harper@gmail.com
*/

#include <stdio.h>
#include <math.h>
#include <time.h>

/* Not every target has a clock, e.g. the Apple II, so only the errors are reported there */
#ifdef CLOCKS_PER_SEC
#define START()		clock()
#define ELAPSED(t)	(clock() - (t))
#else
#define START()		0
#define ELAPSED(t)	0
#endif

static void report(const char *op, clock_t t, double error) {
#ifdef CLOCKS_PER_SEC
	double d;
	d = (double)t / (double)CLOCKS_PER_SEC;
	printf("%s %5.1F %4.1F\n", op, 1000.0 / d, error);
#else
	(void)t;
	printf("%s   n/a %4.1F\n", op, error);
#endif
}

int main() {
	int i;
	double a, b;
	clock_t t;

	printf("           Error\n");
	printf("     FLOPS (ppb)\n");
	for (i = 0, a = 10.0, b = 0.01, t = START(); i < 1000; ++i)
		a += b;
	report("FADD", ELAPSED(t), 1000000.0 * fabs(1.0 - a / 20.0));

	for (i = 0, a = 20.0, b = 0.01, t = START(); i < 1000; ++i)
		a -= b;
	report("FSUB", ELAPSED(t), 1000000.0 * fabs(1.0 - a / 10.0));

	for (i = 0, a = 10.0, b = 1.001, t = START(); i < 1000; ++i)
		a *= b;
	report("FMUL", ELAPSED(t), 1000000.0 * fabs(1.0 - a / 27.1692393223559));

	for (i = 0, a = 10.0, b = 1.001, t = START(); i < 1000; ++i)
		a /= b;
	report("FDIV", ELAPSED(t), 1000000.0 * fabs(1.0 - a / 3.68063304288818));

	return 0;
}
