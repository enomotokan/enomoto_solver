// 時計の取り替え (LD_PRELOAD)。clock_gettime(CLOCK_MONOTONIC) を「主の求解スレッドが読んだ回数 × 1 µs」の決まった時計にし、選んだ呼び出し箇所だけに
// 乱数の遅れ (混んだ台の真似) を足す。道筋が変われば、その箇所の時計が道筋を決めている。
//   VC_SEED=種 (0 = 遅れなし)、VC_SITES=ファイル (1 行 1 つの 16 進の番地。なければ全部の箇所に遅れ)、VC_LOG=ファイル (読んだ箇所の一覧を終わりに書く)
//   VC_SCALE=乱数の遅れの倍率 (既定 1)
//   VC_STEP=1 回の読みで進むナノ秒 (既定 1000)
//   VC_FREEZE=1: 時計を止める (同じプロセスで同時に解いた時に、共有の状態だけを見分ける)
//   VC_MAIN=スレッド名 (既定 enomoto-0)。箇所 = _core.abi3.so の中の、標準ライブラリの外で最初の戻り番地 (VC_STD=ファイル: 標準ライブラリの番地の範囲)
#define _GNU_SOURCE
#include <dlfcn.h>
#include <execinfo.h>
#include <link.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
#define H 65536
static uintptr_t lo, hi; static volatile int st; static uint64_t ticks = 1, extra, rngs; static int all = 1;
static uintptr_t S[H], K[H]; static uint64_t C[H]; static uintptr_t R[60000][2]; static int nr, frz; static uint64_t step = 1000, scale = 1;
static __thread int mine, busy;
static int phdr(struct dl_phdr_info *i, size_t s, void *d) {
  if (i->dlpi_name && strstr(i->dlpi_name, "_core.abi3.so")) { lo = i->dlpi_addr; for (int k = 0; k < i->dlpi_phnum; k++) { uintptr_t e = lo + i->dlpi_phdr[k].p_vaddr + i->dlpi_phdr[k].p_memsz; if (e > hi) hi = e; } }
  return 0; }
static int find(uintptr_t *t, uintptr_t v, int put) { unsigned h = (v * 11400714819323198485ull) >> 48; while (t[h] && t[h] != v) h = (h + 1) % H; if (put) t[h] = v; return t[h] == v ? (int)h : -1; }
static void fini(void) { char *f = getenv("VC_LOG"); if (!f) return; FILE *o = fopen(f, "w"); for (int i = 0; i < H; i++) if (K[i]) fprintf(o, "%lx %lu\n", K[i], C[i]); fclose(o); }
static void init(void) {
  dl_iterate_phdr(phdr, 0); if (!hi) return;
  frz = getenv("VC_FREEZE") != 0;
  char *q = getenv("VC_SCALE"); if (q) scale = strtoull(q, 0, 10);
  q = getenv("VC_STEP"); if (q) step = strtoull(q, 0, 10);
  char *s = getenv("VC_SEED"); rngs = s ? strtoull(s, 0, 10) : 0;
  char b[128]; char *f = getenv("VC_STD"); FILE *o = f ? fopen(f, "r") : 0; if (o) { while (nr < 60000 && fgets(b, 128, o)) { sscanf(b, "%lx %lx", &R[nr][0], &R[nr][1]); nr++; } fclose(o); }
  f = getenv("VC_SITES"); if (f && (o = fopen(f, "r"))) { all = 0; while (fgets(b, 128, o)) find(S, strtoull(b, 0, 16), 1); fclose(o); }
  void *p[2]; backtrace(p, 2); atexit(fini); st = 1; }
static int is_std(uintptr_t a) { int l = 0, r = nr; while (l < r) { int m = (l + r) / 2; if (R[m][1] <= a) l = m + 1; else r = m; } return l < nr && R[l][0] <= a; }
int clock_gettime(clockid_t c, struct timespec *t) {
  if (c != CLOCK_MONOTONIC || busy) return syscall(SYS_clock_gettime, c, t);
  busy = 1; if (!st) init();
  if (!mine) { char n[17] = {0}; prctl(PR_GET_NAME, n); char *m = getenv("VC_MAIN"); mine = !strcmp(n, m ? m : "enomoto-0") ? 1 : 2; }
  uint64_t v;
  if (st && mine == 1) {
    ticks++; v = ticks * step + extra;
    if (rngs || getenv("VC_LOG")) {
      void *p[24]; int n = backtrace(p, 24); uintptr_t a = 0;
      for (int i = 1; i < n; i++) { uintptr_t q = (uintptr_t)p[i]; if (q >= lo && q < hi && !is_std(q - lo)) { a = q - lo; break; } }
      if (!a) a = 1; // 箇所が分からない読み
      { int h = find(K, a, 1); C[h]++; }
      if (rngs && (all || find(S, a, 0) >= 0)) {
        rngs ^= rngs << 13; rngs ^= rngs >> 7; rngs ^= rngs << 17; uint64_t u = rngs % 1000;
        v += scale * (u < 700 ? rngs / 1000 % 50000 : u < 970 ? rngs / 1000 % 3000000 : rngs / 1000 % 60000000); } }
  } else v = ticks * step + extra;
  if (frz) v = 0;
  v += 1000000000000ull; t->tv_sec = v / 1000000000; t->tv_nsec = v % 1000000000; busy = 0; return 0; }
