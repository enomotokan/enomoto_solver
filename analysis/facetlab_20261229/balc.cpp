// つり合いの行と矛盾のカット (README 3 節) の分離。g++ -O2 -shared -fPIC -o balc.so balc.cpp
// 行を Σ_P a x' <= Σ_N b y' + d (a, b > 0、x' = 下限からの量) と書く。x'_i > 0 のとき伝播で y'_j = 0 に決まる組 (i, j) を「両立しない」とし、
// Σ_S a x' <= Σ_{N(S)} b y' + max(d, 0) の破れが最大の S を、最小カット (最大流) で求める。
#include <vector>
#include <cmath>
#include <algorithm>
#include <chrono>
#include <queue>
#include <cstring>
using namespace std; typedef vector<int> VI; typedef vector<double> VD;
static const double INF = 1e20;
struct Prob {
  int n, m; const int *rs, *ri; const double *rv; const double *lb, *ub, *rl, *ru; const unsigned char *isint; VI cs, ci; VD cv;
  VD lo, up; vector<pair<int, pair<double, double>>> trail; VI inq; long long work = 0, cap = 0;
  void init() { cs.assign(n + 1, 0); int z = rs[m]; ci.resize(z); cv.resize(z); for (int k = 0; k < z; k++) cs[ri[k] + 1]++; for (int j = 0; j < n; j++) cs[j + 1] += cs[j]; VI p(cs.begin(), cs.end() - 1); for (int i = 0; i < m; i++) for (int k = rs[i]; k < rs[i + 1]; k++) { ci[p[ri[k]]] = i; cv[p[ri[k]]++] = rv[k]; } lo.assign(lb, lb + n); up.assign(ub, ub + n); inq.assign(m, 0); }
  void set(int j, double l, double u) { trail.push_back({j, {lo[j], up[j]}}); lo[j] = l; up[j] = u; }
  void undo() { while (!trail.empty()) { auto &t = trail.back(); lo[t.first] = t.second.first; up[t.first] = t.second.second; trail.pop_back(); } }
  // 伝播。矛盾なら false。cap は 1 回の手間の上限 (越えたら途中で止める = 見つけた分だけ使うので正しさは変わらない)
  bool prop(int j0) {
    queue<int> q; auto push = [&](int j) { for (int k = cs[j]; k < cs[j + 1]; k++) if (!inq[ci[k]]) { inq[ci[k]] = 1; q.push(ci[k]); } }; push(j0); bool ok = true; long long w0 = work;
    while (!q.empty()) { int i = q.front(); q.pop(); inq[i] = 0; if (!ok || work - w0 > cap) continue; work += rs[i + 1] - rs[i];
      double mn = 0, mx = 0; int nn = 0, nx = 0; for (int k = rs[i]; k < rs[i + 1]; k++) { int j = ri[k]; double a = rv[k], l = a > 0 ? lo[j] : up[j], u = a > 0 ? up[j] : lo[j]; if (fabs(l) >= INF) nn++; else mn += a * l; if (fabs(u) >= INF) nx++; else mx += a * u; }
      double t = 1e-6 * max(1.0, max(fabs(ru[i]) < INF ? fabs(ru[i]) : 0, fabs(rl[i]) < INF ? fabs(rl[i]) : 0)); if ((!nn && ru[i] < INF && mn > ru[i] + t) || (!nx && rl[i] > -INF && mx < rl[i] - t)) { ok = false; continue; }
      if ((ru[i] >= INF || nn > 1) && (rl[i] <= -INF || nx > 1)) continue;
      for (int k = rs[i]; k < rs[i + 1]; k++) { int j = ri[k]; double a = rv[k], L = lo[j], U = up[j]; if (U - L < 1e-9) continue; double nl = L, nu = U;
        if (ru[i] < INF) { double c = a > 0 ? L : U; int inf = fabs(c) >= INF; if (nn - inf == 0) { double r = (ru[i] - (mn - (inf ? 0 : a * c))) / a; if (a > 0) nu = min(nu, r); else nl = max(nl, r); } }
        if (rl[i] > -INF) { double c = a > 0 ? U : L; int inf = fabs(c) >= INF; if (nx - inf == 0) { double r = (rl[i] - (mx - (inf ? 0 : a * c))) / a; if (a > 0) nl = max(nl, r); else nu = min(nu, r); } }
        if (isint[j]) { nl = ceil(nl - 1e-6); nu = floor(nu + 1e-6); } if (nl > nu + 1e-6) { ok = false; break; }
        double g = isint[j] ? 0.5 : max(1e-3, 1e-2 * (U - L < INF ? U - L : 1.0)); bool cl = nl > L + g || (!isint[j] && nl > L + 1e-9 && nl > U - 1e-9), cu = nu < U - g || (nu < L + 1e-9 && U > L + 1e-9);
        if (cl || cu) { double l2 = cl ? min(nl, U) : L, u2 = cu ? max(nu, L) : U; if (u2 < l2) u2 = l2;
          double c0 = a > 0 ? L : U, c1 = a > 0 ? l2 : u2; if (c0 != c1) { if (fabs(c0) >= INF) { nn--; mn += a * c1; } else mn += a * (c1 - c0); } c0 = a > 0 ? U : L; c1 = a > 0 ? u2 : l2; if (c0 != c1) { if (fabs(c0) >= INF) { nx--; mx += a * c1; } else mx += a * (c1 - c0); }
          set(j, l2, u2); push(j); } } }
    return ok; }
};
struct Dinic { struct E { int t; double c; }; vector<E> e; vector<VI> g; VI d, it; void init(int n) { e.clear(); g.assign(n, {}); } void add(int a, int b, double c) { g[a].push_back(e.size()); e.push_back({b, c}); g[b].push_back(e.size()); e.push_back({a, 0}); }
  bool bfs(int s, int t) { d.assign(g.size(), -1); d[s] = 0; queue<int> q; q.push(s); while (!q.empty()) { int u = q.front(); q.pop(); for (int i : g[u]) if (e[i].c > 1e-11 && d[e[i].t] < 0) { d[e[i].t] = d[u] + 1; q.push(e[i].t); } } return d[t] >= 0; }
  double dfs(int u, int t, double f) { if (u == t) return f; for (int &k = it[u]; k < (int)g[u].size(); k++) { int i = g[u][k]; if (e[i].c > 1e-11 && d[e[i].t] == d[u] + 1) { double r = dfs(e[i].t, t, min(f, e[i].c)); if (r > 0) { e[i].c -= r; e[i ^ 1].c += r; return r; } } } return 0; }
  double flow(int s, int t) { double f = 0, r; while (bfs(s, t)) { it.assign(g.size(), 0); while ((r = dfs(s, t, 1e30)) > 0) f += r; } return f; } };
extern "C" int balc(int n, int m, const int *rs, const int *ri, const double *rv, const double *lb, const double *ub, const double *rl, const double *ru, const unsigned char *isint, const double *x, const unsigned char *use, double tl, long long cap, int single, int maxnz, int *os, int *oi, double *ov, double *orh, int *orow, double *stat) {
  Prob P; P.n = n; P.m = m; P.rs = rs; P.ri = ri; P.rv = rv; P.lb = lb; P.ub = ub; P.rl = rl; P.ru = ru; P.isint = isint; P.cap = cap; P.init(); auto T = chrono::steady_clock::now(); auto el = [&] { return chrono::duration<double>(chrono::steady_clock::now() - T).count(); };
  // 列ごとに「下限より上なら 0 になる (下限に決まる) 列」の一覧。伝播は 1 度だけ
  vector<VI> Z(n); vector<char> done(n, 0), dead(n, 0), full(n, 1); int nc = 0, nz = 0, np = 0, nr = 0; os[0] = 0; VI mark(n, -1); Dinic D; int stamp = 0;
  auto probe = [&](int j) { if (done[j]) return; done[j] = 1; np++; if (P.up[j] - P.lo[j] < 1e-9) return; double l = isint[j] ? P.lo[j] + 1 : P.lo[j]; 
    // 連続の列は「下限より上」だけが言える: 変数の上限の行 a x + b z <= c で、x が下限より上なら z が決まるかを見る (z を片側に置くと x が下限に決まるか)
    bool ok = true; if (isint[j]) { P.set(j, l, P.up[j]); ok = P.prop(j); } else { for (int k = P.cs[j]; k < P.cs[j + 1] && ok; k++) { int i = P.ci[k]; if (rs[i + 1] - rs[i] != 2) continue; int o = ri[rs[i]] == j ? rs[i] + 1 : rs[i]; int z = ri[o]; double a = P.cv[k], b = rv[o]; if (!isint[z] || lb[z] != 0 || ub[z] != 1) continue;
        for (int s = 0; s < 2; s++) { double u = INF; if (a > 0 && ru[i] < INF) u = (ru[i] - b * s) / a; if (a < 0 && rl[i] > -INF) u = min(u, (rl[i] - b * s) / a); if (a < 0 && ru[i] < INF) {} if (a > 0 && rl[i] > -INF) {}
          if (u <= lb[j] + 1e-9 && P.up[z] - P.lo[z] > .5) { P.set(z, 1 - s, 1 - s); ok = P.prop(z); break; } } } }
    if (!ok) dead[j] = 1; else { for (auto &t : P.trail) { int q = t.first; if (q != j && mark[q] != stamp && P.up[q] <= lb[q] + 1e-9 && ub[q] > lb[q] + 1e-9) { mark[q] = stamp; Z[j].push_back(q); } } stamp++; sort(Z[j].begin(), Z[j].end()); } P.undo(); };
  VI ord; for (int i = 0; i < m; i++) if (use[i]) ord.push_back(i);
  for (int i : ord) for (int side = 0; side < 2; side++) { if (el() > tl) goto end; double b0 = side ? -rl[i] : ru[i], sg = side ? -1 : 1; if (b0 >= INF || rs[i + 1] - rs[i] < 2) continue;
      VI A, B; bool bad = false; double d = b0, sx = 0; VD ca, cb; int nposA = 0;
      for (int k = rs[i]; k < rs[i + 1]; k++) { int j = ri[k]; double a = sg * rv[k]; if (lb[j] <= -INF) { bad = true; break; } d -= a * lb[j]; double w = max(0.0, x[j] - lb[j]); if (a > 0) { if (w > 1e-9 && ub[j] > lb[j]) { A.push_back(j); ca.push_back(a); sx += a * w; nposA++; } } else { B.push_back(j); cb.push_back(-a); } }
      if (bad || A.empty() || B.empty()) continue; double d0 = max(d, 0.0); if (sx <= d0 + 1e-7) continue; nr++;
      for (int j : A) { probe(j); if (el() > tl) goto end; } VI pos(B.size()); 
      // 最小カット: 点 0 = 源, 1..|A|, 流れのある B, 定数, 吸い込み
      VI Bi; for (size_t t = 0; t < B.size(); t++) if (x[B[t]] - lb[B[t]] > 1e-12) Bi.push_back(t); bool any = false; int na = A.size(), nb = Bi.size(); D.init(na + nb + 3); int S0 = 0, C = na + nb + 1, T0 = na + nb + 2;
      if ((long long)na * nb > 4000000) continue;
      for (int t = 0; t < na; t++) { int j = A[t]; D.add(S0, 1 + t, ca[t] * (x[j] - lb[j])); if (dead[j]) { any = true; continue; } D.add(1 + t, C, 1e30); for (int r = 0; r < nb; r++) { if (binary_search(Z[j].begin(), Z[j].end(), B[Bi[r]])) any = true; else D.add(1 + t, 1 + na + r, 1e30); } }
      if (!any) continue; for (int r = 0; r < nb; r++) D.add(1 + na + r, T0, cb[Bi[r]] * (x[B[Bi[r]]] - lb[B[Bi[r]]])); D.add(C, T0, d0); double f = D.flow(S0, T0);
      double mxc = 0; auto emit = [&](const VI &S) { // S = A の番号の組
        // N(S): S のどれかと両立する B
        VI cnt(B.size(), 0); int live = 0; for (int t : S) if (!dead[A[t]]) { live++; for (size_t r = 0; r < B.size(); r++) if (binary_search(Z[A[t]].begin(), Z[A[t]].end(), B[r])) cnt[r]++; }
        double v = 0, rh = live ? d0 : 0, nrm = 0; int z0 = nz; if (nz + (int)S.size() + (int)B.size() > maxnz) return; for (int t : S) { oi[nz] = A[t]; ov[nz++] = ca[t]; rh += ca[t] * lb[A[t]]; v += ca[t] * x[A[t]]; nrm += ca[t] * ca[t]; }
        if (live) for (size_t r = 0; r < B.size(); r++) if (cnt[r] < live) { oi[nz] = B[r]; ov[nz++] = -cb[r]; rh -= cb[r] * lb[B[r]]; v -= cb[r] * x[B[r]]; nrm += cb[r] * cb[r]; }
        if ((v - rh) / sqrt(nrm) < 1e-4) { nz = z0; return; } orh[nc] = rh; orow[nc] = i; os[++nc] = nz; };
      if (nc + na + 1 >= 200000) goto end;
      if (single) { for (int t = 0; t < na; t++) emit({t}); }
      else if (sx - f > 1e-6 * max(1.0, sx)) { VI S; for (int t = 0; t < na; t++) if (D.d[1 + t] >= 0) S.push_back(t); emit(S); } (void)mxc; }
end:
  stat[0] = el(); stat[1] = np; stat[2] = nr; stat[3] = P.work; long long nd = 0; for (int j = 0; j < n; j++) nd += dead[j]; stat[4] = nd; return nc;
}
// ノードの境界の伝播 (lb・ub を締めて書き戻す)。矛盾なら 0
extern "C" int nprop(int n, int m, const int *rs, const int *ri, const double *rv, double *lb, double *ub, const double *rl, const double *ru, const unsigned char *isint, int j) {
  Prob P; P.n = n; P.m = m; P.rs = rs; P.ri = ri; P.rv = rv; P.lb = lb; P.ub = ub; P.rl = rl; P.ru = ru; P.isint = isint; P.cap = 2000000000LL; P.init(); if (!P.prop(j)) return 0;
  for (int k = 0; k < n; k++) { lb[k] = P.lo[k]; ub[k] = P.up[k]; } return 1; }
