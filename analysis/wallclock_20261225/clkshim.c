/* 時計だけを速く・遅くする LD_PRELOAD (実時間の決め打ちで道筋が変わる所を探す)。_core から呼ばれた clock_gettime (壁時計・スレッドの CPU 時計) の、
 * 最初の読みからの経過を CLKF_SCALE 倍にする。CLKF_REC=<ファイル> で呼び出し元 (戻り番地の並び) と回数を書き、
 * CLKF_SITES=<ファイル> (_core の中の番地を 1 行 1 つ、16 進) があれば、その番地を通る読みだけを変える。CLKF_NOT=1 ならその番地以外を変える。
 * gcc -O2 -shared -fPIC -o clkshim.so clkshim.c -ldl -lpthread */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <link.h>
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <unwind.h>
static int (*real)(clockid_t, struct timespec *);
static double scale = 1; static char *rec; static int inv, nsite; static unsigned long *site;
static unsigned long lo, hi, base; static double t0m; static pthread_mutex_t mu = PTHREAD_MUTEX_INITIALIZER;
static __thread int busy;
#define NF 9
#define NH 65536
static struct { unsigned long f[NF]; unsigned long n; } H[NH];
static int cb(struct dl_phdr_info *i, size_t s, void *d) {
    if (!i->dlpi_name || !strstr(i->dlpi_name, "_core")) return 0;
    for (int k = 0; k < i->dlpi_phnum; k++) if (i->dlpi_phdr[k].p_type == PT_LOAD && (i->dlpi_phdr[k].p_flags & PF_X)) {
        base = i->dlpi_addr; lo = base + i->dlpi_phdr[k].p_vaddr; hi = lo + i->dlpi_phdr[k].p_memsz; }
    return 1;
}
static void dump(void) {
    if (!rec) return; char p[4096]; snprintf(p, sizeof p, "%s", rec); FILE *f = fopen(p, "w"); if (!f) return;
    for (int i = 0; i < NH; i++) if (H[i].n) { fprintf(f, "%lu", H[i].n); for (int k = 0; k < NF; k++) fprintf(f, " %lx", H[i].f[k]); fprintf(f, "\n"); }
    fclose(f);
}
static void term(int x) { dump(); _exit(143); } /* 途中で止めるとき (SIGTERM) も記録を書く */
__attribute__((constructor)) static void init(void) {
    real = dlsym(RTLD_NEXT, "clock_gettime"); char *s = getenv("CLKF_SCALE"); if (s) scale = atof(s);
    rec = getenv("CLKF_REC"); inv = getenv("CLKF_NOT") != 0;
    if ((s = getenv("CLKF_SITES"))) { FILE *f = fopen(s, "r"); site = malloc(8 * 100000); while (f && fscanf(f, "%lx", &site[nsite]) == 1) nsite++; if (f) fclose(f); if (!nsite) { site[0] = 1; nsite = 1; } }
    if (rec) { atexit(dump); signal(SIGTERM, term); }
    struct timespec t; real(1, &t); t0m = t.tv_sec + t.tv_nsec * 1e-9;
}
struct st { unsigned long f[NF]; int n; };
static _Unwind_Reason_Code tr(struct _Unwind_Context *c, void *d) {
    struct st *s = d; unsigned long a = _Unwind_GetIP(c);
    if (a >= lo && a < hi) { s->f[s->n++] = a - base; if (s->n >= NF) return _URC_END_OF_STACK; }
    return _URC_NO_REASON;
}
int clock_gettime(clockid_t c, struct timespec *t) {
    if (!real) real = dlsym(RTLD_NEXT, "clock_gettime");
    int r = real(c, t); if (r || busy || (c != 1 && c != 3)) return r;
    unsigned long ra = (unsigned long)__builtin_return_address(0);
    if (!hi) { busy = 1; dl_iterate_phdr(cb, 0); busy = 0; }
    if (!hi || ra < lo || ra >= hi) return r;
    int hit = 1;
    if (rec || nsite) {
        struct st s; memset(&s, 0, sizeof s); busy = 1; _Unwind_Backtrace(tr, &s); busy = 0;
        if (nsite) { int in = 0; for (int k = 0; k < s.n && !in; k++) for (int j = 0; j < nsite; j++) if (s.f[k] == site[j]) { in = 1; break; } hit = in != inv; }
        if (rec) { unsigned long h = 0; for (int k = 0; k < NF; k++) h = h * 1000003 + s.f[k]; h ^= h >> 17; pthread_mutex_lock(&mu);
            for (unsigned i = h % NH, z = 0; z < NH; z++, i = (i + 1) % NH) { if (!H[i].n) memcpy(H[i].f, s.f, sizeof s.f); if (!memcmp(H[i].f, s.f, sizeof s.f)) { H[i].n++; break; } }
            pthread_mutex_unlock(&mu); }
    }
    if (hit && scale != 1) { double v = t->tv_sec + t->tv_nsec * 1e-9, b = c == 1 ? t0m : 0, x = b + (v - b) * scale; t->tv_sec = (time_t)x; t->tv_nsec = (long)((x - (double)t->tv_sec) * 1e9); if (t->tv_nsec < 0) t->tv_nsec = 0; if (t->tv_nsec > 999999999) t->tv_nsec = 999999999; }
    return 0;
}
