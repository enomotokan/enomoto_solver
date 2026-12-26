/* 命令数を数える道具 (valgrind) の中で、秒の上限が早く効いて道筋が変わらないように、始めからの経過を 1/SLOWCLK 倍に見せる時計。
   gcc -O2 -shared -fPIC slowclk.c -o slowclk.so -ldl、LD_PRELOAD で使う */
#define _GNU_SOURCE
#include <stdlib.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
static long long base[16]; static double k;
int clock_gettime(clockid_t c, struct timespec *t) {
    long r = syscall(SYS_clock_gettime, c, t);
    if (r || c < 0 || c >= 16) return (int)r;
    if (k == 0) { const char *s = getenv("SLOWCLK"); k = s ? atof(s) : 1; }
    long long n = t->tv_sec * 1000000000LL + t->tv_nsec;
    if (!base[c]) base[c] = n;
    n = base[c] + (long long)((n - base[c]) / k);
    t->tv_sec = n / 1000000000LL; t->tv_nsec = n % 1000000000LL;
    return 0;
}
