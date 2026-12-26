/* valgrind の下で時計を 1/SCALE の速さで進め、時計を見る判断を普段の走りに近づける (LD_PRELOAD) */
#define _GNU_SOURCE
#include <time.h>
#include <sys/syscall.h>
#include <unistd.h>
#include <stdlib.h>
static struct timespec b[2]; static int init[2]; static double sc=0;
int clock_gettime(clockid_t c, struct timespec *t){
  int r=syscall(SYS_clock_gettime,c,t); if(r||c>1) return r;
  if(sc==0){char*e=getenv("SLOWCLK");sc=e?atof(e):60;}
  if(!init[c]){b[c]=*t;init[c]=1;}
  double d=((t->tv_sec-b[c].tv_sec)+(t->tv_nsec-b[c].tv_nsec)*1e-9)/sc;
  long s=(long)d; long n=b[c].tv_nsec+(long)((d-s)*1e9);
  t->tv_sec=b[c].tv_sec+s+n/1000000000; t->tv_nsec=n%1000000000; return 0; }
