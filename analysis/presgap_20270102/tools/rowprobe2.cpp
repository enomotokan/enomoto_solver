// 行の試し: 行の活動 Σ a x を 1 本の列と見て「端の値」と仮定し、伝播 (段 1) とその下の 1 列ずつの試し (段 2) で矛盾すれば端を 1 段締める。
// 使い方: rowprobe2 <入力 (rowprobe2.py が書く)> <段 1 の秒> <段 2 の秒> <段 2 の 1 行の手間の上限 (非零の何倍)> <mode>。mode = row: 行の試し、col: 0-1 の列の段 1 の試しを飽きるまで
#include <cstdio>
#include <string>
#include <cstdlib>
#include <cmath>
#include <vector>
#include <deque>
#include <algorithm>
#include <chrono>
#include <cstring>
#include <numeric>
using namespace std; typedef double D; const D INF=1e29;
int m,n; long nz; vector<int> rp,ri,cp,ci; vector<D> rv,cv,rl,ru,lb,ub,lpx,mn,mx; vector<int> nmn,nmx; vector<char> in,inq; long W=0; vector<int> Q;
struct T{int k,j;D v;}; vector<T> tr; // k: 0 lb 1 ub 2 rl 3 ru
double now(){static auto t0=chrono::steady_clock::now(); return chrono::duration<double>(chrono::steady_clock::now()-t0).count();}
void shift(int j,bool up,D o,D w){ // 境界 o → w の活動の直し
  for(int e=cp[j];e<cp[j+1];e++){ int i=ci[e]; D a=cv[e]; bool lo=(a>0)!=up; D&s=lo?mn[i]:mx[i]; int&c=lo?nmn[i]:nmx[i]; if(fabs(o)>=INF)c--; else s-=a*o; if(fabs(w)>=INF)c++; else s+=a*w; if(!inq[i]){inq[i]=1;Q.push_back(i);} } W+=cp[j+1]-cp[j]; }
void setb(int j,bool up,D w){ D&b=up?ub[j]:lb[j]; tr.push_back({up,j,b}); D o=b; b=w; shift(j,up,o,w); }
void clearq(){ for(int i:Q)inq[i]=0; Q.clear(); }
void undo(size_t k){ clearq(); while(tr.size()>k){ T t=tr.back(); tr.pop_back(); if(t.k<2){ D&b=t.k?ub[t.j]:lb[t.j]; D o=b; b=t.v; shift(t.j,t.k,o,t.v);} else (t.k==2?rl:ru)[t.j]=t.v; } clearq(); }
bool prop(long cap){ long w0=W; size_t h=0; bool ok=true;
  for(;h<Q.size();h++){ int i=Q[h]; inq[i]=0; D L=rl[i],U=ru[i]; D tl=1e-6*(1+min(fabs(L),1e6)),tu=1e-6*(1+min(fabs(U),1e6));
    if((U<INF&&!nmn[i]&&mn[i]>U+tu)||(L>-INF&&!nmx[i]&&mx[i]<L-tl)){ok=false;h++;break;}
    bool a=U<INF&&nmn[i]<2&&(nmn[i]||nmx[i]||mx[i]>U+tu), b=L>-INF&&nmx[i]<2&&(nmx[i]||nmn[i]||mn[i]<L-tl); if(!a&&!b)continue; if(W-w0>cap)continue; W+=rp[i+1]-rp[i];
    for(int e=rp[i];e<rp[i+1]&&ok;e++){ int j=ri[e]; if(lb[j]==ub[j])continue; D v=rv[e]; if(fabs(v)<1e-9)continue;
      for(int s=0;s<2;s++){ if(!(s?b:a))continue; // s=0: <=U で v>0 なら上、s=1: >=L で v>0 なら下
        bool up=(v>0)==(s==0); D c=s?(v>0?ub[j]:lb[j]):(v>0?lb[j]:ub[j]); int k=(s?nmx[i]:nmn[i])-(fabs(c)>=INF); if(k)continue; D r=(s?mx[i]:mn[i])-(fabs(c)>=INF?0:v*c); D x=((s?L:U)-r)/v;
        if(in[j])x=up?floor(x+1e-6):ceil(x-1e-6);
        D o=up?ub[j]:lb[j]; if(fabs(x)>1e9)continue; D g=in[j]?.5:max(1e-3*max(1.,fabs(x)),fabs(ub[j]-lb[j])<INF?.05*(ub[j]-lb[j]):0.); if(up?x<o-g:x>o+g){ D ot=up?lb[j]:ub[j]; if(up?x<ot-1e-6*(1+fabs(ot)):x>ot+1e-6*(1+fabs(ot))){ok=false;break;} if(up?x<ot:x>ot)x=ot; setb(j,up,x);} } }
    if(!ok){h++;break;} }
  for(size_t k=h;k<Q.size();k++)inq[Q[k]]=0; Q.clear(); return ok; }
bool tryfix(int j,D v,long cap){ if(lb[j]<v)setb(j,0,v); if(ub[j]>v)setb(j,1,v); return prop(cap); }
// 段 2: いまの境界の下で 0-1 の列を 1 本ずつ試す。矛盾が出れば true。列の順は触った行の近く → 残り
bool deep(long cap,long one,double tend,size_t from){ long w0=W; vector<int> C; vector<char> s(n,0); auto put=[&](int j){ if(!s[j]&&in[j]&&lb[j]==0&&ub[j]==1){s[j]=1;C.push_back(j);} };
  size_t k1=tr.size(); for(size_t k=from;k<k1;k++)if(tr[k].k<2){int j=tr[k].j; for(int e=cp[j];e<cp[j+1];e++){int i=ci[e]; if(rp[i+1]-rp[i]<=200)for(int f=rp[i];f<rp[i+1];f++)put(ri[f]);}} for(int j=0;j<n;j++)put(j);
  bool ch=true; for(int it=0;it<4&&ch;it++){ ch=false; for(int j:C){ if(lb[j]==ub[j])continue; if(W-w0>cap||now()>tend)return false; for(int v=1;v>=0;v--){ size_t k=tr.size(); bool ok=tryfix(j,v,one); undo(k); if(!ok){ ch=true; if(!tryfix(j,1-v,one))return true; break; } } } } return false; }
int main(int c,char**a){ FILE*f=fopen(a[1],"rb"); long h[3]; if(fread(h,8,3,f)!=3)return 1; m=h[0];n=h[1];nz=h[2]; double t1=atof(a[2]),t2=atof(a[3]),mul=atof(a[4]); bool col=!strcmp(a[5],"col");
  auto R=[&](auto&v,size_t k){v.resize(k); if(fread(v.data(),sizeof(v[0]),k,f)!=k)exit(1);}; R(rp,m+1);R(ri,nz);R(rv,nz);R(rl,m);R(ru,m);R(lb,n);R(ub,n);R(in,n);R(lpx,n); fclose(f);
  cp.assign(n+1,0); for(int j:ri)cp[j+1]++; for(int j=0;j<n;j++)cp[j+1]+=cp[j]; ci.resize(nz);cv.resize(nz); {auto p=cp; for(int i=0;i<m;i++)for(int e=rp[i];e<rp[i+1];e++){int q=p[ri[e]]++;ci[q]=i;cv[q]=rv[e];}}
  mn.assign(m,0);mx=mn;nmn.assign(m,0);nmx=nmn;inq.assign(m,0); for(int i=0;i<m;i++){ for(int e=rp[i];e<rp[i+1];e++){int j=ri[e];D v=rv[e],p=v>0?lb[j]:ub[j],q=v>0?ub[j]:lb[j]; if(fabs(p)>=INF)nmn[i]++;else mn[i]+=v*p; if(fabs(q)>=INF)nmx[i]++;else mx[i]+=v*q;} inq[i]=1;Q.push_back(i);}
  now(); long one=max(2000000L,2*nz); bool ok=prop(20*nz+1000000); size_t basefix=tr.size(); tr.clear();
  if(!ok){printf("{\"err\": \"base infeasible\"}\n");return 0;}
  if(col){ vector<int> C; for(int j=0;j<n;j++)if(in[j]&&lb[j]==0&&ub[j]==1)C.push_back(j); int fx=0,seen=0,it=0; bool ch=true,bad=false; vector<int> F; for(;it<5&&ch&&!bad&&now()<t1;it++){ch=false; for(int j:C){ if(lb[j]==ub[j])continue; if(now()>t1)break; seen++; for(int v=1;v>=0;v--){ size_t k=tr.size(); bool o=tryfix(j,v,one); undo(k); if(!o){ fx++; ch=true; F.push_back(j); if(!tryfix(j,1-v,one))bad=true; break; } } if(bad)break; } }
    printf("{\"mode\": \"col\", \"bin\": %zu, \"fixed\": %d, \"rounds\": %d, \"done\": %s, \"bad\": %s, \"t\": %.2f, \"work\": %.3g}\n",C.size(),fx,it,(!ch||bad)?"true":"false",bad?"true":"false",now(),(D)W); FILE*g=fopen((string(a[1])+".out").c_str(),"wb"); fwrite(lb.data(),8,n,g);fwrite(ub.data(),8,n,g);fclose(g); return 0; }
  struct Z{D s;int i;bool up;D g;}; vector<Z> C; vector<D> act(m,0); int ncand=0; for(int i=0;i<m;i++){ int z=0; D g=0; bool b=true; for(int e=rp[i];e<rp[i+1];e++){act[i]+=rv[e]*lpx[ri[e]]; if(lb[ri[e]]==ub[ri[e]]&&0)continue; z++; if(!in[ri[e]]||fabs(rv[e]-round(rv[e]))>1e-9||fabs(rv[e])>1e6){b=false;break;} g=g?std::gcd((long)fabs(round(rv[e])),(long)g):fabs(round(rv[e])); }
    if(!b||z<2||g==0)continue; for(int e=rp[i];e<rp[i+1];e++)if(0)act[i]+=0;
    D L=max(rl[i],nmn[i]?-INF:mn[i]),U=min(ru[i],nmx[i]?INF:mx[i]); if(L>-INF){L=g*ceil(L/g-1e-6);} if(U<INF)U=g*floor(U/g+1e-6); if(L>=U)continue;
    if(L>-INF){ncand++; if(act[i]<L+g-1e-6)C.push_back({(L+g-act[i])/g/sqrt((D)z),i,false,g});} if(U<INF){ncand++; if(act[i]>U-g+1e-6)C.push_back({(act[i]-U+g)/g/sqrt((D)z),i,true,g});} }
  stable_sort(C.begin(),C.end(),[](const Z&p,const Z&q){return p.s>q.s;}); int s1=0,h1=0,s2=0,h2=0; long w1=0; double tt1=0; vector<pair<int,int>> H; vector<char> dn(C.size(),0); W=0; if(getenv("ONLY2")){ vector<Z> K; for(char*q=strtok(getenv("ONLY2"),",");q;q=strtok(0,",")){int r,u; if(sscanf(q,"%d:%d",&r,&u)==2)for(auto&z:C)if(z.i==r&&z.up==(u==1))K.push_back(z);} C=K; dn.assign(C.size(),0); } if(getenv("ONLY")){ vector<Z> K; for(char*q=strtok(getenv("ONLY"),",");q;q=strtok(0,","))for(auto&z:C)if(z.i==atoi(q)&&!z.up)K.push_back(z); C=K; }
  // 1 つ試す: 戻り値 0 = 締まらない、1 = 段 1、2 = 段 2
  auto test=[&](Z&z,bool dp,double tend)->int{ int i=z.i; D L=max(rl[i],nmn[i]?-INF:mn[i]),U=min(ru[i],nmx[i]?INF:mx[i]); if(L>-INF)L=z.g*ceil(L/z.g-1e-6); if(U<INF)U=z.g*floor(U/z.g+1e-6); if(L>=U)return -1;
    size_t k=tr.size(); if(z.up){if(U>=INF)return -1;tr.push_back({2,i,rl[i]});rl[i]=U;}else{if(L<=-INF)return -1;tr.push_back({3,i,ru[i]});ru[i]=L;} if(!inq[i]){inq[i]=1;Q.push_back(i);} int r=!prop(one)?1:dp&&deep((long)(mul*nz),one,tend,k)?2:0; undo(k);
    if(r){ if(z.up)ru[i]=U-z.g; else rl[i]=L+z.g; if(!inq[i]){inq[i]=1;Q.push_back(i);} if(!prop(20*one)){return -9;} H.push_back({i,z.up}); } return r; };
  int bad=0; for(size_t k=0;k<C.size()&&now()<t1;k++){ int r=test(C[k],false,t1); if(r==-9){bad=1;break;} s1++; if(r==1){h1++;dn[k]=1;} if(r<0)dn[k]=1; } tt1=now(); w1=W; size_t H1=H.size(); double te=tt1+t2,ft=-1;
  for(size_t k=0;k<C.size()&&now()<te&&!bad;k++){ if(dn[k])continue; long wa=W; int r=test(C[k],true,te); if(getenv("ONLY"))fprintf(stderr,"row %d up %d len %d -> %d work/nz %.1f t %.2f\n",C[k].i,C[k].up,rp[C[k].i+1]-rp[C[k].i],r,(D)(W-wa)/nz,now()); if(r==-9){bad=1;break;} s2++; if(r>0){h2++; if(ft<0)ft=now()-tt1;} }
  int nf=0; for(int j=0;j<n;j++)if(in[j]&&lb[j]==ub[j])nf++;
  printf("{\"mode\": \"row\", \"ends\": %d, \"cand\": %zu, \"seen1\": %d, \"hit1\": %d, \"t1\": %.2f, \"work1\": %.3g, \"seen2\": %d, \"hit2\": %d, \"first2\": %.2f, \"t2\": %.2f, \"work2\": %.3g, \"bad\": %d}\n",ncand,C.size(),s1,h1,tt1,(D)w1,s2,h2,ft,now()-tt1,(D)(W-w1),bad);
  FILE*g=fopen((string(a[1])+".out").c_str(),"wb"); fwrite(rl.data(),8,m,g);fwrite(ru.data(),8,m,g);fwrite(lb.data(),8,n,g);fwrite(ub.data(),8,n,g); fclose(g); }
