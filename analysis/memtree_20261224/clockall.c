/* 時計を種類ごとに CLK_<番号> 倍の速さで進める (LD_PRELOAD)。1 = 壁時計 (MONOTONIC)、2 = プロセスの CPU 時間、3 = スレッドの CPU 時間。
 * gcc -O2 -shared -fPIC -o clockall.so clockall.c。例: CLK_3=0.5 ならスレッドの CPU 時間だけ半分に見せる */
#define _GNU_SOURCE
#include <time.h>
#include <sys/syscall.h>
#include <unistd.h>
#include <stdlib.h>
static struct timespec b; static volatile int st = 0; static double m[4];
int clock_gettime(clockid_t c, struct timespec *t) {
  int r = syscall(SYS_clock_gettime, c, t); if (r || c < 1 || c > 3) return r;
  if (!st) { syscall(SYS_clock_gettime, 1, &b); for (int i = 1; i < 4; i++) { char n[6] = "CLK_0"; n[4] = '0' + i; char *e = getenv(n); m[i] = e ? atof(e) : 1; } st = 1; }
  if (m[c] == 1) return 0;
  double o = c == 1 ? b.tv_sec : 0, d = ((t->tv_sec - o) + (t->tv_nsec - (c == 1 ? b.tv_nsec : 0)) * 1e-9) * m[c]; if (d < 0) d = 0;
  long s = (long)d, n = (c == 1 ? b.tv_nsec : 0) + (long)((d - s) * 1e9); t->tv_sec = (long)o + s + n / 1000000000; t->tv_nsec = n % 1000000000; return 0; }
