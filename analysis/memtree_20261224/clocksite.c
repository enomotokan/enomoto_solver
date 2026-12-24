/* 時計の読み手ごとに時刻をずらす (LD_PRELOAD)。gcc -O2 -shared -fPIC -o clocksite.so clocksite.c -ldl -lgcc_s
 * CLOCKSITE_OUT=<file>  読み手 (モジュール _core の中の呼び出し元の番地の列) と回数を終わりに書く
 * CLOCKSITE_PICK=<16 進,…>  この番地が鎖の始めの DEPTH 個にある読み手にだけ、始めからの時間を CLOCKSITE_MUL 倍して見せる */
#define _GNU_SOURCE
#include <time.h>
#include <sys/syscall.h>
#include <unistd.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <dlfcn.h>
#include <pthread.h>
#include <unwind.h>
#define DEPTH 6
#define NT 65536
static struct timespec b0; static int st = 0; static double mul = 1; static unsigned long pick[4096]; static int np = 0; static char *out;
static struct { unsigned long k[DEPTH]; unsigned long n; } T[NT]; static pthread_mutex_t mu = PTHREAD_MUTEX_INITIALIZER;
static unsigned long lo = 0, hi = 0; static __thread int in = 0;
struct C { unsigned long a[DEPTH]; int n; int seen; };
static _Unwind_Reason_Code cb(struct _Unwind_Context *c, void *p) {
  struct C *x = p; unsigned long ip = _Unwind_GetIP(c);
  if (ip >= lo && ip < hi) { x->a[x->n++] = ip - 1 - lo; if (x->n == DEPTH) return _URC_END_OF_STACK; }
  return ++x->seen > 14 ? _URC_END_OF_STACK : _URC_NO_REASON; }
static void fin(void) { in = 1; FILE *f = fopen(out, "w"); if (!f) return;
  for (int i = 0; i < NT; i++) if (T[i].n) { fprintf(f, "%lu", T[i].n); for (int j = 0; j < DEPTH; j++) fprintf(f, " %lx", T[i].k[j]); fputc('\n', f); } fclose(f); }
static void find(void) { FILE *f = fopen("/proc/self/maps", "r"); char l[1024]; unsigned long a, e;
  while (f && fgets(l, sizeof l, f)) if (strstr(l, "/_core.") && sscanf(l, "%lx-%lx", &a, &e) == 2) { if (!lo || a < lo) lo = a; if (e > hi) hi = e; } if (f) fclose(f); }
int clock_gettime(clockid_t c, struct timespec *t) {
  int r = syscall(SYS_clock_gettime, c, t); if (r || c != CLOCK_MONOTONIC || in) return r;
  in = 1;
  if (!st) { pthread_mutex_lock(&mu); if (!st) { b0 = *t; char *e = getenv("CLOCKSITE_MUL"); if (e) mul = atof(e); out = getenv("CLOCKSITE_OUT"); if (out) atexit(fin);
      e = getenv("CLOCKSITE_PICK"); while (e && *e && np < 4096) { pick[np++] = strtoul(e, &e, 16); if (*e == ',') e++; } st = 1; } pthread_mutex_unlock(&mu); }
  static int tries = 0; if (!hi && (++tries & 63) == 0) find();
  if (hi) { struct C x = {{0}, 0, 0}; _Unwind_Backtrace(cb, &x); int hit = 0;
    for (int i = 0; i < x.n && !hit; i++) for (int j = 0; j < np; j++) if (x.a[i] == pick[j]) { hit = 1; break; }
    if (hit) { double d = ((t->tv_sec - b0.tv_sec) + (t->tv_nsec - b0.tv_nsec) * 1e-9) * mul; long s = (long)d, n = b0.tv_nsec + (long)((d - s) * 1e9); t->tv_sec = b0.tv_sec + s + n / 1000000000; t->tv_nsec = n % 1000000000; }
    if (out && x.n) { unsigned long h = 0; for (int i = 0; i < DEPTH; i++) h = (h ^ x.a[i]) * 0x9E3779B97F4A7C15ul; h >>= 48; pthread_mutex_lock(&mu);
      for (int q = 0; q < NT; q++, h = (h + 1) % NT) if (!T[h].n || !memcmp(T[h].k, x.a, sizeof x.a)) { memcpy(T[h].k, x.a, sizeof x.a); T[h].n++; break; } pthread_mutex_unlock(&mu); } }
  in = 0; return 0; }
