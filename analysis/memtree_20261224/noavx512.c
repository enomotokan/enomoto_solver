/* このプロセスにだけ AVX-512 (と AMX) がないように見せる (LD_PRELOAD)。CPUID フォールト (ARCH_SET_CPUID) を使うので、/proc/cpuinfo に cpuid_fault が要る。
 * gcc -O2 -shared -fPIC -o noavx512.so noavx512.c。NOAVX2=1 なら AVX2・FMA も隠す */
#define _GNU_SOURCE
#include <signal.h>
#include <ucontext.h>
#include <unistd.h>
#include <stdlib.h>
#include <sys/syscall.h>
#include <cpuid.h>
static int no2;
static void h(int sig, siginfo_t *si, void *u) {
  ucontext_t *c = u; greg_t *g = c->uc_mcontext.gregs; unsigned char *ip = (unsigned char *)g[REG_RIP];
  if (ip[0] != 0x0f || ip[1] != 0xa2) { signal(SIGSEGV, SIG_DFL); return; }
  unsigned l = g[REG_RAX], s = g[REG_RCX], a, b, cc, d;
  syscall(SYS_arch_prctl, 0x1012, 1); __cpuid_count(l, s, a, b, cc, d); syscall(SYS_arch_prctl, 0x1012, 0);
  if (l == 7 && s == 0) { b &= ~((1u<<16)|(1u<<17)|(1u<<21)|(1u<<26)|(1u<<27)|(1u<<28)|(1u<<30)|(1u<<31)); cc &= ~((1u<<1)|(1u<<6)|(1u<<11)|(1u<<12)|(1u<<14)); d &= ~((1u<<2)|(1u<<3)|(1u<<8)|(1u<<22)|(1u<<23)|(1u<<24)|(1u<<25)); if (no2) b &= ~(1u<<5); }
  if (l == 1 && no2) cc &= ~(1u<<12);
  g[REG_RAX] = a; g[REG_RBX] = b; g[REG_RCX] = cc; g[REG_RDX] = d; g[REG_RIP] += 2; }
__attribute__((constructor)) static void init(void) { no2 = getenv("NOAVX2") != 0; struct sigaction s = {0}; s.sa_sigaction = h; s.sa_flags = SA_SIGINFO | SA_NODEFER; sigaction(SIGSEGV, &s, 0); syscall(SYS_arch_prctl, 0x1012, 0); }
