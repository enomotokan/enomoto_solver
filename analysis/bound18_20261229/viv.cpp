// 0-1 の列だけの行 (係数は整数) の節の強化。入力 (stdin): n m、行ごとに 長さ 下 上 (列 係数)...。
// 1 列ずつ x_i = 1 (と 0) を仮定して伝播し、(1) 矛盾すれば固定、(2) 行 x_i <= Σ_{S} x_j (係数 -1 が 1 つ、+1 が残り、下限 0 の形) から x_i=1 で 0 になる x_j を落とす。固定と変化がなくなるまで R 回。
// 出力: "F 列 値"、"C i j1 j2 ..." (x_i <= Σ x_j の強めた形)、"P i j" (x_i と x_j は同時に 1 になれない。組の中だけ)
#include <cstdio>
#include <vector>
#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <ctime>
using namespace std; typedef vector<pair<int,double>> Row;
int n,m; vector<Row> R; vector<double> L,U; vector<vector<pair<int,double>>> col; vector<signed char> v; vector<int> tr; vector<double> mn,mx,am; const double E=1e-6;
bool setv(int j,int x){ if(v[j]!=-1) return v[j]==x; v[j]=x; tr.push_back(j); for(auto&p:col[j]){ double a=p.second; int r=p.first; if(x){ if(a>0) mn[r]+=a; else mx[r]+=a; } else { if(a>0) mx[r]-=a; else mn[r]-=a; } } return true; }
void undo(size_t k){ while(tr.size()>k){ int j=tr.back(); tr.pop_back(); int x=v[j]; v[j]=-1; for(auto&p:col[j]){ double a=p.second; int r=p.first; if(x){ if(a>0) mn[r]-=a; else mx[r]-=a; } else { if(a>0) mx[r]+=a; else mn[r]+=a; } } } }
bool prop(size_t h){ for(;h<tr.size();h++){ int j=tr[h]; for(auto&p:col[j]){ int r=p.first; if(mn[r]>U[r]+E||mx[r]<L[r]-E) return false; double su=U[r]-mn[r], sl=mx[r]-L[r]; if(su>=am[r]-E&&sl>=am[r]-E) continue;
  for(auto&q:R[r]) if(v[q.first]==-1){ double a=q.second; if(fabs(a)>su+E){ if(!setv(q.first,a>0?0:1)) return false; } else if(fabs(a)>sl+E){ if(!setv(q.first,a>0?1:0)) return false; } } } } return true; }
void addrow(Row r,double l,double u){ int k=R.size(); double a=0,b=0,w=0; for(auto&q:r) w=max(w,fabs(q.second)); am.push_back(w); for(auto&q:r){ double x=q.second; if(v[q.first]==1){a+=x;b+=x;} else if(v[q.first]==-1){ if(x>0)b+=x; else a+=x; } } R.push_back(r); L.push_back(l); U.push_back(u); mn.push_back(a); mx.push_back(b); for(auto&q:r) col[q.first].push_back({k,q.second}); }
int main(int c,char**w){ int RR=atoi(w[1]); int NOSTR=c>2?atoi(w[2]):0; double TL=c>3?atof(w[3]):1e18; clock_t c0=clock(); bool stop=false; // 2 番目 1: 強めた節を戻さない (ふつうのプロービングだけの対照)、3 番目: 秒の上限
  if(scanf("%d %d",&n,&m)!=2) return 1; col.resize(n); v.assign(n,-1); for(int i=0;i<m;i++){ int k; double l,u; if(scanf("%d %lf %lf",&k,&l,&u)!=3) return 1; Row r(k); for(auto&q:r) if(scanf("%d %lf",&q.first,&q.second)!=2) return 1; addrow(r,l,u); }
 // はじめの伝播
 { for(int r=0;r<m;r++){ double su=U[r]-mn[r], sl=mx[r]-L[r]; for(auto&q:R[r]) if(v[q.first]==-1){ double a=q.second; if(fabs(a)>su+E) setv(q.first,a>0?0:1); else if(fabs(a)>sl+E) setv(q.first,a>0?1:0); } } if(!prop(0)){ puts("INFEASIBLE"); return 0; } }
 // 節: x_i <= Σ x_j
 vector<int> head; vector<vector<int>> cl; vector<vector<int>> byh(n); for(int r=0;r<m;r++){ int neg=-1,cn=0; bool ok=true; double s=0; for(auto&q:R[r]) if(fabs(fabs(q.second)-1)>1e-9) ok=false; if(!ok) continue; for(int sg:{1,-1}){ double hi=sg>0?U[r]:-L[r]; if(fabs(hi)>E) continue; cn=0; for(auto&q:R[r]) if(sg*q.second>0){ cn++; neg=q.first; } if(cn!=1||R[r].size()<3) continue; vector<int> t; for(auto&q:R[r]) if(sg*q.second<0) t.push_back(q.first); byh[neg].push_back(cl.size()); head.push_back(neg); cl.push_back(t); } }
 fprintf(stderr,"節 %zu\n",cl.size()); if(cl.empty()&&c>2){ puts("S 0 0 0 0 0 0"); return 0; } // 節がなければ 2 つの腕は同じ
 vector<vector<int>> conf(n);
 for(int it=0;it<RR;it++){ long drop=0,fix=0,units=0; for(int i=0;i<n;i++){ if(v[i]!=-1) continue; if(double(clock()-c0)/CLOCKS_PER_SEC>TL){ stop=true; break; } size_t k=tr.size(); if(!setv(i,1)||!prop(k)){ undo(k); setv(i,0); fix++; if(!prop(k)){ puts("INFEASIBLE"); return 0; } continue; }
   vector<int> z; for(size_t q=k+1;q<tr.size();q++) if(v[tr[q]]==0) z.push_back(tr[q]); vector<pair<int,vector<int>>> ch; for(int e:byh[i]){ vector<int> t; for(int j:cl[e]) if(v[j]!=0) t.push_back(j); if(t.size()<cl[e].size()) ch.push_back({e,t}); }
   undo(k); sort(z.begin(),z.end()); conf[i]=z; if(!NOSTR) for(auto&q:ch){ drop+=cl[q.first].size()-q.second.size(); cl[q.first]=q.second; Row r; r.push_back({i,1}); for(int j:q.second) r.push_back({j,-1}); addrow(r,-1e9,0); if(q.second.empty()) { size_t k2=tr.size(); setv(i,0); prop(k2); } } }
  // 逆向きの節: 行 Σ<=2 と組の中の対: i と j が同時に 1 になれない対を 2 項の行として足す
  long pr=0; for(size_t e=0;e<cl.size();e++){ int i=head[e]; if(v[i]!=-1) continue; }
  fprintf(stderr,"回 %d: 落とした項 %ld、固定 %ld、行 %zu、固定の合計 %zu\n",it,drop,fix,R.size(),tr.size()); printf("S %d %ld %ld %zu %d %.2f\n",it,drop,fix,tr.size(),(int)stop,double(clock()-c0)/CLOCKS_PER_SEC); if(stop||(!drop&&!fix)) break; }
 for(int j:tr) printf("F %d %d\n",j,(int)v[j]); for(size_t e=0;e<cl.size();e++) if(v[head[e]]==-1){ printf("C %d",head[e]); for(int j:cl[e]) if(v[j]==-1) printf(" %d",j); puts(""); }
 for(int i=0;i<n;i++) if(v[i]==-1&&!conf[i].empty()){ printf("P %d",i); for(int j:conf[i]) if(v[j]==-1) printf(" %d",j); puts(""); } }
