// arXiv 2612.26756 の軽い試し固定 (light probing) と普通のプロービングを、同じ問題・同じ根の境界から独立に回して比べる (src は使わない)。
// g++ -O2 -std=c++17 -o light light.cpp ; ./light 問題.txt 前処理の終わり.edges 秒の上限 > 1 行の JSON
// 入力 (prep.py が書く): "n m nnz" / 列ごと "整数か 下限 上限" / 行ごと "下限 上限 長さ (列 係数)..."
// 腕: l4 = 論文の既定 (行ごとに |係数| の大きい 0-1 列 4 本だけを起点)、li = 起点の制限なし、l2 = li を 2 巡 (1 巡目の範囲で残りの活動量を強める。
//     論文の「既に知っている含意で強める」にあたる)、full = 不動点までの伝播 (普通のプロービング)
// どの腕も見つけたものを途中で当てはめない (集合を比べるため)。よって full ⊇ l2 ⊇ li ⊇ l4 になるはず
#include <bits/stdc++.h>
using namespace std; typedef double D; const D INF = 1e20, EPS = 1e-6;
int n, m; vector<char> isint; vector<D> lo, up, rl, ru; vector<int> rs, rc, cs, cr; vector<D> rv, cv;
vector<D> mn, mx; vector<int> in_, ix_; // 行の最小・最大活動量と無限の数
long long work = 0;
inline void contrib(D a, D l, D u, D& p, D& q) { if (a > 0) { p = l <= -INF ? -INF : a * l; q = u >= INF ? INF : a * u; } else { p = u >= INF ? -INF : a * u; q = l <= -INF ? INF : a * l; } }
void act(int r, const vector<D>& L, const vector<D>& U, D& a, D& b, int& ia, int& ib) { a = b = 0; ia = ib = 0; for (int k = rs[r]; k < rs[r + 1]; k++) { D p, q; contrib(rv[k], L[rc[k]], U[rc[k]], p, q); if (p <= -INF) ia++; else a += p; if (q >= INF) ib++; else b += q; } work += rs[r + 1] - rs[r]; }
inline D tolr(D x) { return EPS * max(1.0, fabs(x)); }
// 行 r の活動量から列 k の境界を出す。返り値: 新しい [nl, nu]
inline void implied(int r, int k, D a, D b, int ia, int ib, D l, D u, D& nl, D& nu) {
  D v = rv[k], p, q; contrib(v, l, u, p, q); nl = -INF; nu = INF; int j = rc[k];
  if (ru[r] < INF && (ia == 0 || (ia == 1 && p <= -INF))) { D res = ia == 0 ? a - p : a, t = (ru[r] - res) / v; if (v > 0) nu = min(nu, t); else nl = max(nl, t); }
  if (rl[r] > -INF && (ib == 0 || (ib == 1 && q >= INF))) { D res = ib == 0 ? b - q : b, t = (rl[r] - res) / v; if (v > 0) nl = max(nl, t); else nu = min(nu, t); }
  if (isint[j]) { if (nu < INF) nu = floor(nu + EPS); if (nl > -INF) nl = ceil(nl - EPS); } else { if (nu < INF) nu += 1e-7 * max(1.0, fabs(nu)); if (nl > -INF) nl -= 1e-7 * max(1.0, fabs(nl)); }
}
inline bool better(int j, D nl, D nu, D l, D u, bool& bl, bool& bu) { // 連続列は幅が 1e-3 倍以上縮むときだけ
  D w = (l > -INF && u < INF) ? u - l : INF; bl = nl > l + EPS && (isint[j] || l <= -INF || nl - l > 1e-3 * min(w, max(1.0, fabs(l)) * 1e3)); bu = nu < u - EPS && (isint[j] || u >= INF || u - nu > 1e-3 * min(w, max(1.0, fabs(u)) * 1e3)); return bl || bu; }
bool bad(D l, D u) { return l > u + tolr(u); }
bool infeas(int r, D a, D b, int ia, int ib) { return (ia == 0 && a > ru[r] + tolr(ru[r] < INF ? ru[r] : 0)) || (ib == 0 && b < rl[r] - tolr(rl[r] > -INF ? rl[r] : 0)); }
vector<D> L, U; vector<char> mark; vector<int> touched, q; vector<char> inq; vector<D> A, B; vector<int> IA, IB; vector<char> rowt; vector<int> rowl;
void setb(int j, D l, D u) { if (!mark[j]) { mark[j] = 1; touched.push_back(j); } L[j] = l; U[j] = u; }
void undo() { for (int j : touched) { mark[j] = 0; L[j] = lo[j]; U[j] = up[j]; } touched.clear(); for (int r : rowl) { rowt[r] = 0; A[r] = mn[r]; B[r] = mx[r]; IA[r] = in_[r]; IB[r] = ix_[r]; } rowl.clear(); }
// 境界を変え、行の活動量を直す (full)
void chg(int j, D l, D u) {
  for (int k = cs[j]; k < cs[j + 1]; k++) { int r = cr[k]; if (!rowt[r]) { rowt[r] = 1; rowl.push_back(r); } D p, q0, p2, q2; contrib(cv[k], L[j], U[j], p, q0); contrib(cv[k], l, u, p2, q2);
    if (p <= -INF) IA[r]--; else A[r] -= p; if (p2 <= -INF) IA[r]++; else A[r] += p2; if (q0 >= INF) IB[r]--; else B[r] -= q0; if (q2 >= INF) IB[r]++; else B[r] += q2;
    if (!inq[r]) { inq[r] = 1; q.push_back(r); } }
  work += cs[j + 1] - cs[j]; setb(j, l, u); }
bool prop(long long cap) { // 不動点まで。false = 矛盾
  long long w0 = work; size_t h = 0; bool ok = true;
  for (; h < q.size(); h++) { int r = q[h]; inq[r] = 0; if (!ok || work - w0 > cap) continue; if (infeas(r, A[r], B[r], IA[r], IB[r])) { ok = false; continue; }
    if ((ru[r] >= INF || IA[r] > 1) && (rl[r] <= -INF || IB[r] > 1)) continue; work += rs[r + 1] - rs[r];
    for (int k = rs[r]; k < rs[r + 1]; k++) { int j = rc[k]; if (L[j] == U[j]) continue; D nl, nu; implied(r, k, A[r], B[r], IA[r], IB[r], L[j], U[j], nl, nu); bool bl, bu; if (!better(j, nl, nu, L[j], U[j], bl, bu)) continue; D l = bl ? nl : L[j], u = bu ? nu : U[j]; if (bad(l, u)) { ok = false; break; } if (l > u) l = u; chg(j, l, u); } }
  q.clear(); return ok; }
struct Out { vector<signed char> fix; vector<D> nl, nu; vector<array<D, 4>> eq; vector<pair<int, int>> conf; long long nimpl = 0, w = 0; int probed = 0, cand = 0; double sec = 0; bool infeasible = false; };
int main(int c, char** v) {
  FILE* f = fopen(v[1], "r"); long long nz; if (fscanf(f, "%d %d %lld", &n, &m, &nz) != 3) return 1; isint.resize(n); lo.resize(n); up.resize(n); for (int j = 0; j < n; j++) { int t; if (fscanf(f, "%d %lf %lf", &t, &lo[j], &up[j]) != 3) return 1; isint[j] = t; }
  rl.resize(m); ru.resize(m); rs.assign(1, 0); rc.reserve(nz); rv.reserve(nz); for (int r = 0; r < m; r++) { int k; if (fscanf(f, "%lf %lf %d", &rl[r], &ru[r], &k) != 3) return 1; while (k--) { int j; D a; if (fscanf(f, "%d %lf", &j, &a) != 2) return 1; rc.push_back(j); rv.push_back(a); } rs.push_back(rc.size()); } fclose(f);
  cs.assign(n + 1, 0); for (int j : rc) cs[j + 1]++; for (int j = 0; j < n; j++) cs[j + 1] += cs[j]; cr.resize(rc.size()); cv.resize(rc.size()); vector<int> posk(rc.size()); { auto p = cs; for (int r = 0; r < m; r++) for (int k = rs[r]; k < rs[r + 1]; k++) { int j = rc[k]; cr[p[j]] = r; posk[p[j]] = k; cv[p[j]++] = rv[k]; } }
  double TL = atof(v[3]); auto now = [] { return chrono::duration<double>(chrono::steady_clock::now().time_since_epoch()).count(); };
  // 根の伝播を先に済ませる
  mn.resize(m); mx.resize(m); in_.resize(m); ix_.resize(m); auto acts = [&] { for (int r = 0; r < m; r++) act(r, lo, up, mn[r], mx[r], in_[r], ix_[r]); }; acts(); L = lo; U = up; A = mn; B = mx; IA = in_; IB = ix_; mark.assign(n, 0); inq.assign(m, 1); rowt.assign(m, 0); for (int r = 0; r < m; r++) q.push_back(r);
  bool ok = prop((long long)4e9); lo = L; up = U; for (int j : touched) mark[j] = 0; touched.clear(); for (int r : rowl) rowt[r] = 0; rowl.clear(); acts(); A = mn; B = mx; IA = in_; IB = ix_; inq.assign(m, 0); if (!ok) { printf("{\"root\":\"infeasible\"}\n"); return 0; }
  auto bin = [&](int j) { return isint[j] && lo[j] == 0 && up[j] == 1; }; long long nbin = 0; for (int j = 0; j < n; j++) nbin += bin(j);
  // 起点の印 (行ごとに |係数| の大きい順の 4 本)。同じ値は列の番号順
  vector<char> top(rc.size(), 0); for (int r = 0; r < m; r++) { vector<pair<D, int>> t; for (int k = rs[r]; k < rs[r + 1]; k++) if (bin(rc[k])) t.push_back({-fabs(rv[k]), k}); int K = min<int>(4, t.size()); partial_sort(t.begin(), t.begin() + K, t.end()); for (int i = 0; i < K; i++) top[t[i].second] = 1; }
  vector<D> s0l(n), s0u(n); vector<char> in0(n, 0);
  auto run = [&](int mode) { Out o; o.fix.assign(n, -1); o.nl = lo; o.nu = up; double t0 = now(); work = 0; vector<int> ord; for (int j = 0; j < n; j++) if (bin(j)) ord.push_back(j); o.cand = ord.size();
    // 普通のプロービングは列の非零の多い順 (打ち切るときに短い列へ偏らないよう)
    if (mode == 3) stable_sort(ord.begin(), ord.end(), [&](int a, int b) { return cs[a + 1] - cs[a] > cs[b + 1] - cs[b]; });
    for (int x : ord) { if (now() - t0 > TL) break; o.probed++; bool bads[2]; vector<int> t0v; vector<pair<int, int>> cf;
      for (int s = 0; s < 2; s++) { bool good = true;
        if (mode == 3) { chg(x, s, s); good = prop((long long)2e8); }
        else { setb(x, s, s); for (int pass = 0; pass < (mode == 2 ? 2 : 1) && good; pass++) for (int k = cs[x]; k < cs[x + 1] && good; k++) { int r = cr[k]; if (mode == 0 && !top[posk[k]]) continue; D a, b; int ia, ib;
              if (pass == 0) { a = mn[r]; b = mx[r]; ia = in_[r]; ib = ix_[r]; D p, q0; contrib(cv[k], 0, 1, p, q0); a += cv[k] * s - p; b += cv[k] * s - q0; } else act(r, L, U, a, b, ia, ib);
              if (infeas(r, a, b, ia, ib)) { good = false; break; } if ((ru[r] >= INF || ia > 1) && (rl[r] <= -INF || ib > 1)) continue; work += rs[r + 1] - rs[r];
              for (int e = rs[r]; e < rs[r + 1]; e++) { int j = rc[e]; if (j == x) continue; D bl0 = pass ? L[j] : lo[j], bu0 = pass ? U[j] : up[j]; if (bl0 == bu0) continue; D nl, nu; implied(r, e, a, b, ia, ib, bl0, bu0, nl, nu); bool bl, bu; if (!better(j, nl, nu, L[j], U[j], bl, bu)) continue; D l = bl ? nl : L[j], u = bu ? nu : U[j]; if (bad(l, u)) { good = false; break; } if (l > u) l = u; setb(j, l, u);
                if (pass) { D p, q0, p2, q2; contrib(rv[e], bl0, bu0, p, q0); contrib(rv[e], l, u, p2, q2); if (p <= -INF) { ia--; } else a -= p; if (p2 <= -INF) ia++; else a += p2; if (q0 >= INF) ib--; else b -= q0; if (q2 >= INF) ib++; else b += q2; } } } }
        bads[s] = !good; if (good) for (int j : touched) if (j != x) { o.nimpl++; if (bin(j) && L[j] == U[j]) cf.push_back({2 * x + (1 - s), 2 * j + (L[j] > 0.5)}); }
        if (s == 0) { if (good) for (int j : touched) if (j != x) { in0[j] = 1; s0l[j] = L[j]; s0u[j] = U[j]; t0v.push_back(j); } }
        else if (good && !bads[0]) { for (int j : touched) if (j != x && in0[j]) { D l = min(L[j], s0l[j]), u = max(U[j], s0u[j]); o.nl[j] = max(o.nl[j], l); o.nu[j] = min(o.nu[j], u); if (s0l[j] == s0u[j] && L[j] == U[j] && L[j] != s0l[j]) o.eq.push_back({(D)x, (D)j, s0l[j], L[j]}); } }
        else if (good && bads[0]) for (int j : touched) if (j != x) { o.nl[j] = max(o.nl[j], L[j]); o.nu[j] = min(o.nu[j], U[j]); }
        if (s == 1 && !good && !bads[0]) for (int j : t0v) { o.nl[j] = max(o.nl[j], s0l[j]); o.nu[j] = min(o.nu[j], s0u[j]); }
        undo(); }
      for (int j : t0v) in0[j] = 0; if (bads[0] && bads[1]) o.infeasible = true; else if (bads[0]) o.fix[x] = 1; else if (bads[1]) o.fix[x] = 0;
      if (o.conf.size() < 30000000) for (auto& e : cf) o.conf.push_back({min(e.first, e.second), max(e.first, e.second)}); }
    o.sec = now() - t0; o.w = work; for (int j = 0; j < n; j++) { if (o.fix[j] >= 0) { o.nl[j] = o.nu[j] = o.fix[j]; } } sort(o.conf.begin(), o.conf.end()); o.conf.erase(unique(o.conf.begin(), o.conf.end()), o.conf.end()); return o; };
  // 前処理の終わり: 列の境界・残ったか、衝突の表・含意
  vector<D> fl(n, -INF), fu(n, INF); vector<char> kept(n, 0), fixd(n, 0); vector<pair<int, int>> E; bool have = false, haveE = true; char head[4000] = ""; if ((f = fopen(v[2], "r"))) { char* ln = nullptr; size_t cap = 0; while (getline(&ln, &cap, f) > 0) { if (ln[0] == 'C') { int j, k, ii; D a, b, l, u; if (sscanf(ln + 1, "%d %lf %lf %lf %lf %d %d", &j, &a, &b, &l, &u, &k, &ii) == 7 && j < n) { fl[j] = l; fu[j] = u; kept[j] = k == 1; fixd[j] = k == 2 || (k == 1 && l == u); have = true; } } else if (ln[0] == 'E') { int a, b; sscanf(ln + 1, "%d %d", &a, &b); E.push_back({a, b}); } else if (!strncmp(ln, "X edges_skipped", 15)) haveE = false; else if (ln[0] == 'H') { ln[strcspn(ln, "\n")] = 0; strncpy(head, ln, 300); } } fclose(f); sort(E.begin(), E.end()); }
  Out F; const char* nm[4] = {"l4", "li", "l2", "full"}; printf("{\"n\":%d,\"m\":%d,\"nnz\":%zu,\"nbin\":%lld,\"final\":\"%s\",\"haveE\":%d", n, m, rc.size(), nbin, head, (int)(have && haveE)); vector<Out> R; for (int i = 0; i < 4; i++) { R.push_back(run(i)); fprintf(stderr, "%s %.2f\n", nm[i], R[i].sec); }
  for (int i = 0; i < 4; i++) { Out& o = R[i]; Out& G = R[3]; long long nf = 0, nt = 0, inf_ = 0, ft = 0, newf = 0, newt = 0, newe = 0, eqg = 0, newc = 0, notfull_f = 0, notfull_t = 0, tint = 0, gonef = 0;
    for (int j = 0; j < n; j++) { bool fx = o.fix[j] >= 0 || (lo[j] < up[j] && o.nl[j] >= o.nu[j] - EPS && isint[j]); if (fx) { nf++; if (have) { if (!kept[j] && !fixd[j]) gonef++; else if (!fixd[j]) newf++; } if (!(G.fix[j] >= 0 || G.nl[j] >= G.nu[j] - EPS)) notfull_f++; continue; }
      bool bl, bu; bool t = better(j, o.nl[j], o.nu[j], lo[j], up[j], bl, bu); if (t) { nt += bl + bu; tint += isint[j] ? bl + bu : 0; if (have && kept[j] && !fixd[j]) { bool cl, cu; better(j, o.nl[j], o.nu[j], fl[j], fu[j], cl, cu); newt += (bl && cl) + (bu && cu); } better(j, o.nl[j], o.nu[j], G.nl[j], G.nu[j], bl, bu); notfull_t += bl + bu; } }
    long long nbe = 0; set<pair<int, int>> se; for (auto& e : o.eq) { int a = e[0], b = e[1]; if (o.fix[a] >= 0 || o.fix[b] >= 0) continue; if (!se.insert({min(a, b), max(a, b)}).second) continue; eqg++; nbe += bin(b); if (have && kept[a] && kept[b] && !fixd[a] && !fixd[b]) newe++; }
    long long nc = 0; for (auto& e : o.conf) { int a = e.first / 2, b = e.second / 2; if (o.fix[a] >= 0 || o.fix[b] >= 0) continue; nc++; if (have && haveE && kept[a] && kept[b] && !fixd[a] && !fixd[b] && !binary_search(E.begin(), E.end(), e)) newc++; }
    printf(",\"%s\":{\"probed\":%d,\"cand\":%d,\"sec\":%.4f,\"work\":%lld,\"infeas\":%d,\"fix\":%lld,\"tight\":%lld,\"tight_int\":%lld,\"eq\":%lld,\"eq_bin\":%lld,\"impl\":%lld,\"conf\":%lld,\"new_fix\":%lld,\"gone_fix\":%lld,\"new_tight\":%lld,\"new_eq\":%lld,\"new_conf\":%lld,\"notfull_fix\":%lld,\"notfull_tight\":%lld}", nm[i], o.probed, o.cand, o.sec, o.w, (int)o.infeasible, nf, nt, tint, eqg, nbe, o.nimpl, nc, newf, gonef, newt, newe, newc, notfull_f, notfull_t); }
  printf("}\n"); }
