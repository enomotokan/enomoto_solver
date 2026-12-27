// 写し・ゼロ埋めの呼び出し元ごとの回数とバイト数 (LD_PRELOAD、1T 用)。_core.so の中からの呼び出しだけ数える
#define _GNU_SOURCE
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <dlfcn.h>
#include <link.h>
#include <pthread.h>
#define N (1<<20)
#define L 9
typedef struct{uint32_t a[L];uint32_t k;uint64_t n,by,big;}E; static E T[N]; static uintptr_t lo,hi; static __thread uintptr_t sb;
static int cb(struct dl_phdr_info*i,size_t s,void*d){ if(i->dlpi_name&&strstr(i->dlpi_name,"_core.cpython")){lo=i->dlpi_addr;for(int k=0;k<i->dlpi_phnum;k++){uintptr_t e=lo+i->dlpi_phdr[k].p_vaddr+i->dlpi_phdr[k].p_memsz;if(e>hi)hi=e;}}return 0;}
static uint64_t calls; static inline void memcpy_(uint32_t*d,uint32_t*s){for(int i=0;i<L;i++){d[i]=s[i];__asm__("":::"memory");}}
static inline __attribute__((always_inline)) void rec(int k,size_t n,uintptr_t ra,uintptr_t*fp){
  if(!lo){ if((++calls&1023)==0) dl_iterate_phdr(cb,0); return; }
  if(ra<lo||ra>=hi) return;
  uintptr_t here=(uintptr_t)&k; uint32_t a[L]={0}; a[0]=ra-lo; uintptr_t*p=(uintptr_t*)fp[0];
  for(int i=1;i<L;i++){ if((uintptr_t)p<=here||(uintptr_t)p>=here+(1<<21)||((uintptr_t)p&7))break; uintptr_t r=p[1]; if(r<lo||r>=hi)break; a[i]=r-lo; here=(uintptr_t)p; p=(uintptr_t*)p[0]; }
  uint64_t h=k; for(int i=0;i<L;i++)h=(h^a[i])*0x9E3779B97F4A7C15ull,h^=h>>29;
  static int used;
  for(h>>=20;;h++){E*e=&T[h&(N-1)]; if(!e->n){ if(used>N*3/4)return; used++; memcpy_(e->a,a); e->k=k;} int ok=e->k==k; for(int i=0;ok&&i<L;i++)ok=e->a[i]==a[i]; if(ok){e->n++;e->by+=n;if(n>=32768)e->big+=n;return;}}
}
extern void*__memcpy_chk(void*,const void*,size_t,size_t);
static void*(*rm)(void*,const void*,size_t); static void*(*rs)(void*,int,size_t);
static void ini(void){ rs=dlsym(RTLD_NEXT,"memset"); rm=dlsym(RTLD_NEXT,"memmove"); }
void*memmove(void*d,const void*s,size_t n){ if(!rm){ini();} rec(0,n,(uintptr_t)__builtin_return_address(0),__builtin_frame_address(0)); return rm(d,s,n);}
void*memcpy(void*d,const void*s,size_t n){ if(!rm){ini();} rec(0,n,(uintptr_t)__builtin_return_address(0),__builtin_frame_address(0)); return rm(d,s,n);}
void*memset(void*d,int v,size_t n){ if(!rs){ volatile char*q=d; static int in; if(in){for(size_t i=0;i<n;i++)q[i]=v;return d;} in=1; ini(); in=0;} rec(1,n,(uintptr_t)__builtin_return_address(0),__builtin_frame_address(0)); return rs(d,v,n);}
__attribute__((destructor)) static void fin(void){ const char*f=getenv("COPYSITE_OUT"); if(!f||!lo)return; FILE*o=fopen(f,"w"); for(int i=0;i<N;i++)if(T[i].n){fprintf(o,"%u",T[i].k);for(int q=0;q<L;q++)fprintf(o," %x",T[i].a[q]);fprintf(o," %lu %lu %lu\n",T[i].n,T[i].by,T[i].big);} fclose(o);}
