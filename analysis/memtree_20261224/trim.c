#include <malloc.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>
static long rss(void){long a=0,b=0;FILE*f=fopen("/proc/self/statm","r");if(f){if(fscanf(f,"%ld %ld",&a,&b)!=2)b=0;fclose(f);}return b/256;}
static void*w(void*p){int s=atoi(getenv("TRIM_SEC"));struct timespec a,b;for(int i=1;;i++){sleep(s);struct mallinfo2 m=mallinfo2();long r0=rss();clock_gettime(CLOCK_MONOTONIC,&a);malloc_trim(0);clock_gettime(CLOCK_MONOTONIC,&b);
fprintf(stderr,"TRIM %d s rss %ld -> %ld MB, %.3f s, arena %zu used %zu free %zu mmap %zu\n",i*s,r0,rss(),(b.tv_sec-a.tv_sec)+1e-9*(b.tv_nsec-a.tv_nsec),m.arena>>20,m.uordblks>>20,m.fordblks>>20,m.hblkhd>>20);}return 0;}
__attribute__((constructor)) static void i(void){pthread_t t;if(getenv("TRIM_SEC"))pthread_create(&t,0,w,0);}
