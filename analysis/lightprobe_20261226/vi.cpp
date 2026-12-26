// arXiv 2607.04313 の VI-aware な行の伝播 (活動度の下限を取るとき、締めたい列と他の 0-1 列の含意・クリークを使う) の数えの核。vi.py が ctypes で呼ぶ
// g++ -O2 -std=c++17 -shared -fPIC -o vi.so vi.cpp
// 行はすべて「Σ a x ≤ b」の片側に分けて持つ (目的の打ち切りの行は最後の片側)。文字 2j = (x_j=1)、2j+1 = (x_j=0)
#include <bits/stdc++.h>
using namespace std; typedef double D; const D INF = 1e20;
static int n, m; static vector<int> S, C, cs, cr; static vector<D> V, cv, b; static vector<char> I; static vector<vector<int>> adj; struct Imp { int j; bool up; D b; }; static vector<vector<Imp>> imp; struct Con { int lit; bool up; D b; }; static vector<vector<Con>> byc;
static vector<vector<vector<pair<D, int>>>> cell; // 片側ごとのクリークの分け (費用, 安い文字)
static long long work; static long long found[4]; // vi が見つけた 0-1 の固定、連続・整数の境界、行の行き止まり
static inline bool isb(int j, const D* l, const D* u) { return I[j] && l[j] == 0 && u[j] == 1; }
extern "C" void init(int n_, int m_, const int* s, const int* c, const D* v, const D* rhs, const char* it, long long ne, const int* e, long long ni, const int* ij, const D* ib, const D* l0, const D* u0) {
  n = n_; m = m_; S.assign(s, s + m + 1); C.assign(c, c + s[m]); V.assign(v, v + s[m]); b.assign(rhs, rhs + m); I.assign(it, it + n); cs.assign(n + 1, 0); for (int j : C) cs[j + 1]++; for (int j = 0; j < n; j++) cs[j + 1] += cs[j]; cr.resize(C.size()); auto p = cs; for (int r = 0; r < m; r++) for (int k = S[r]; k < S[r + 1]; k++) cr[p[C[k]]++] = r;
  adj.assign(2 * n, {}); for (long long i = 0; i < ne; i++) { adj[e[2 * i]].push_back(e[2 * i + 1]); adj[e[2 * i + 1]].push_back(e[2 * i]); } for (auto& a : adj) { sort(a.begin(), a.end()); a.erase(unique(a.begin(), a.end()), a.end()); }
  imp.assign(2 * n, {}); byc.assign(n, {}); for (long long i = 0; i < ni; i++) { int j = ij[3 * i], lit = ij[3 * i + 1]; bool up = ij[3 * i + 2]; imp[lit].push_back({j, up, ib[i]}); byc[j].push_back({lit, up, ib[i]}); }
  for (auto& w : imp) { sort(w.begin(), w.end(), [](const Imp& x, const Imp& y) { return make_tuple(x.j, x.up, x.up ? x.b : -x.b) < make_tuple(y.j, y.up, y.up ? y.b : -y.b); }); w.erase(unique(w.begin(), w.end(), [](const Imp& x, const Imp& y) { return x.j == y.j && x.up == y.up; }), w.end()); }
  cell.assign(m, {}); vector<int> mk(2 * n, -1); int stamp = 0; for (int r = 0; r < m; r++) { vector<pair<D, int>> t; for (int k = S[r]; k < S[r + 1]; k++) { int j = C[k]; if (isb(j, l0, u0)) t.push_back({fabs(V[k]), V[k] > 0 ? 2 * j + 1 : 2 * j}); } stable_sort(t.begin(), t.end(), [](auto& x, auto& y) { return x.first > y.first; });
    // 貪欲: いちばん高い残りの文字から、これまでの全員と衝突するものを足していく
    vector<char> used(t.size(), 0); long long bud = 2000000; for (size_t i = 0; i < t.size(); i++) { if (used[i]) continue; vector<pair<D, int>> g{t[i]}; used[i] = 1; auto& a = adj[t[i].second]; if (!a.empty() && bud > 0) { vector<int> cand; stamp++; for (int q : a) mk[q] = stamp; for (size_t k = i + 1; k < t.size(); k++) if (!used[k] && mk[t[k].second] == stamp) cand.push_back(k); bud -= a.size() + t.size(); while (!cand.empty() && bud > 0) { int k = cand[0]; used[k] = 1; g.push_back(t[k]); auto& w = adj[t[k].second]; vector<int> c2; for (size_t z = 1; z < cand.size(); z++) if (binary_search(w.begin(), w.end(), t[cand[z]].second)) c2.push_back(cand[z]); bud -= 10 * (long long)cand.size(); cand.swap(c2); } } cell[r].push_back(g); } } }
static bool setb(int j, bool up, D x, D* l, D* u, vector<int>& q) { // 境界を 1 つ締める。false = 矛盾
  if (I[j]) x = up ? floor(x + 1e-6) : ceil(x - 1e-6); else { x += (up ? 1 : -1) * 1e-7 * max(1.0, fabs(x)); }
  D w = u[j] - l[j]; if (up) { if (x >= u[j] - 1e-6 || (!I[j] && u[j] < INF && u[j] - x <= 1e-3 * min(w, 1e3 * max(1.0, fabs(u[j]))))) return true; if (x < l[j] - 1e-6 * max(1.0, fabs(l[j]))) return false; u[j] = max(x, l[j]); }
  else { if (x <= l[j] + 1e-6 || (!I[j] && l[j] > -INF && x - l[j] <= 1e-3 * min(w, 1e3 * max(1.0, fabs(l[j]))))) return true; if (x > u[j] + 1e-6 * max(1.0, fabs(u[j]))) return false; l[j] = min(x, u[j]); }
  q.push_back(j); return true; }
static D minact(int r, const D* l, const D* u, int& inf) { D a = 0; inf = 0; for (int k = S[r]; k < S[r + 1]; k++) { D x = V[k] > 0 ? l[C[k]] : u[C[k]]; if (fabs(x) >= INF) inf++; else a += V[k] * x; } work += S[r + 1] - S[r]; return a; }
static bool conseq(int j, D* l, D* u, vector<int>& q) { // 表と含意
  if (I[j] && l[j] == u[j] && l[j] >= 0 && u[j] <= 1) { int lit = l[j] > 0.5 ? 2 * j : 2 * j + 1; work += adj[lit].size() + imp[lit].size(); for (int k : adj[lit]) if (!setb(k / 2, !(k & 1), k & 1 ? 1 : 0, l, u, q)) return false; for (auto& i : imp[lit]) if (!setb(i.j, i.up, i.b, l, u, q)) return false; }
  if (!byc[j].empty()) { work += byc[j].size(); for (auto& c : byc[j]) if (c.up ? l[j] > c.b + 1e-6 * max(1.0, fabs(c.b)) + 1e-6 : u[j] < c.b - 1e-6 * max(1.0, fabs(c.b)) - 1e-6) if (!setb(c.lit / 2, !(c.lit & 1), c.lit & 1 ? 1 : 0, l, u, q)) return false; }
  return true; }
// mode bit0 = 行の束の中のクリークの分け (活動度の下限をクリークで強める)
static D cpraise(int r, const D* l, const D* u) { D s = 0; for (auto& g : cell[r]) if (g.size() > 1) { D mx = 0, t = 0; for (auto& e : g) { int j = e.second / 2; if (l[j] < u[j]) { t += e.first; mx = max(mx, e.first); } } s += t - mx; work += g.size(); } return s; }
static bool base(D* l, D* u, vector<int>& q, vector<char>& inq, deque<int>& R, int cp, long long cap) { long long w0 = work; size_t h = 0;
  while (work - w0 < cap) { if (h < q.size()) { int j = q[h++]; if (!conseq(j, l, u, q)) return false; for (int k = cs[j]; k < cs[j + 1]; k++) if (!inq[cr[k]]) { inq[cr[k]] = 1; R.push_back(cr[k]); } continue; } if (R.empty()) break; int r = R.front(); R.pop_front(); inq[r] = 0; if (b[r] >= INF) continue; int inf; D a = minact(r, l, u, inf); if (inf > 1) continue; D tol = 1e-6 * max(1.0, fabs(b[r])); if (inf == 0 && a > b[r] + tol) return false; if (cp && inf == 0) { D c = cpraise(r, l, u); if (a + c > b[r] + tol) return false; }
    for (int k = S[r]; k < S[r + 1]; k++) { int j = C[k]; if (l[j] == u[j]) continue; D x = V[k] > 0 ? l[j] : u[j]; bool f = fabs(x) >= INF; if (inf && !f) continue; D res = b[r] - (f ? a : a - V[k] * x); if (!setb(j, V[k] > 0, res / V[k], l, u, q)) return false; } }
  q.clear(); for (int r : R) inq[r] = 0; return true; }
// 1 巡の VI。新しい境界を q へ。cp = クリークの分けを使う強い版。rows [r0, r1)
static bool vi(D* l, D* u, vector<int>& q, int r0, int r1, int cp, long long cap) { static vector<D> acc; static vector<int> tl; acc.resize(2 * n, 0); long long w0 = work; vector<array<D, 4>> nb; vector<int> al; vector<char> dummy;
  for (int r = r0; r < r1 && work - w0 < cap; r++) { if (b[r] >= INF) continue; int inf; D a = minact(r, l, u, inf); if (inf > 1) continue; D sl = b[r] - a, tol = 1e-6 * max(1.0, fabs(b[r])); tl.clear(); nb.clear(); auto add = [&](int q0, D x) { if (acc[q0] == 0) tl.push_back(q0); acc[q0] += x; };
    if (inf) { continue; }
    D raise0 = cp ? cpraise(r, l, u) : 0; sl -= raise0; if (sl < -tol) { found[2]++; return false; }
    // 早い打ち切り: 全部の文字が高い側でも余裕に届かないなら何も出ない
    D tot = 0; for (int k = S[r]; k < S[r + 1]; k++) { int j = C[k]; if (l[j] < u[j]) tot += fabs(V[k]) * (u[j] - l[j]); } if (tot <= sl + tol) continue;
    auto pay = [&](int c, D x) { work += adj[c].size() + 1; for (int k : adj[c]) if (l[k / 2] < u[k / 2]) add(k, x); add(c ^ 1, x); };
    if (cp) { static vector<int> st, cnt; static int stamp = 0; st.resize(2 * n, 0); cnt.resize(2 * n, 0); vector<pair<D, int>> g; for (auto& g0 : cell[r]) { g.clear(); for (auto& e : g0) if (l[e.second / 2] < u[e.second / 2]) g.push_back(e); if (g.empty()) continue; if (g.size() == 1) { pay(g[0].second, g[0].first); continue; } vector<int> cur, nx; stamp++; for (size_t i = 0; i < g.size(); i++) { int c = g[i].second; D x = g[i].first - (i + 1 < g.size() ? g[i + 1].first : 0); nx.clear(); auto f = [&](int k) { if (l[k / 2] >= u[k / 2]) return; if (i == 0 ? true : (st[k] == stamp && cnt[k] == (int)i)) { st[k] = stamp; cnt[k] = i + 1; nx.push_back(k); if (x > 0) add(k, x); } }; work += adj[c].size() + 1; for (int k : adj[c]) f(k); f(c ^ 1); cur.swap(nx); if (cur.empty()) break; } } }
    for (int k = S[r]; k < S[r + 1]; k++) { int j = C[k]; if (l[j] == u[j]) continue; D w = fabs(V[k]); if (isb(j, l, u)) { int c = V[k] > 0 ? 2 * j + 1 : 2 * j; if (!cp) pay(c, w); if (!cp) for (auto& i : imp[c]) if (l[i.j] < u[i.j]) nb.push_back({(D)i.j, (D)i.up, i.b, w}); }
      else { work += byc[j].size(); for (auto& c : byc[j]) if (l[c.lit / 2] < u[c.lit / 2] && c.up == (V[k] < 0)) { D x = c.up ? min(u[j] - c.b, u[j] - l[j]) : min(c.b - l[j], u[j] - l[j]); if (x > 0) add(c.lit, w * x); } } }
    vector<int> fx; for (int c : tl) { if (acc[c] > sl + tol) fx.push_back(c); acc[c] = 0; } for (int c : fx) { found[0]++; if (l[c / 2] == u[c / 2] && (l[c / 2] > 0.5) == !(c & 1)) return false; if (l[c / 2] < u[c / 2] && !setb(c / 2, !(c & 1), c & 1 ? 1 : 0, l, u, q)) return false; }
    if (nb.empty() || !fx.empty()) continue; sort(nb.begin(), nb.end(), [](auto& x, auto& y) { if (x[0] != y[0]) return x[0] < y[0]; if (x[1] != y[1]) return x[1] < y[1]; return x[1] ? x[2] < y[2] : x[2] > y[2]; }); work += nb.size();
    static vector<D> co; co.resize(n, 0); for (int k = S[r]; k < S[r + 1]; k++) co[C[k]] = V[k];
    // up=0: 文字 c ⇒ x ≥ b。x < b なら c は偽で行が払う。b の大きい順に足して、余裕を越えたところの b (行に x 自身があれば、その分も) まで下限が上がる
    for (size_t i = 0; i < nb.size();) { size_t e = i; int j = nb[i][0]; bool up = nb[i][1]; D cum = 0, best = up ? INF : -INF; for (; e < nb.size() && nb[e][0] == j && nb[e][1] == up; e++) { cum += nb[e][3]; D t = nb[e][2], w = co[j]; if (!up) { if (w < 0 && u[j] < INF) t = min(t, u[j] - (sl + tol - cum) / -w); else if (cum <= sl + tol) continue; best = max(best, t); } else { if (w > 0 && l[j] > -INF) t = max(t, l[j] + (sl + tol - cum) / w); else if (cum <= sl + tol) continue; best = min(best, t); } } i = e; if (fabs(best) < INF) { size_t z = q.size(); if (!setb(j, up, best, l, u, q)) { for (int k = S[r]; k < S[r + 1]; k++) co[C[k]] = 0; return false; } found[1] += q.size() - z; } }
    for (int k = S[r]; k < S[r + 1]; k++) co[C[k]] = 0; }
  return true; }
// how: 0 = 元の伝播だけ、1 = VI (行だけ)、2 = VI (打ち切りの行も)、3 = 2 + クリークの分け。seed = 変えた列。返り値 1 = 矛盾なし。out: [手間, vi の手間, 0-1 の固定, 他の境界]
extern "C" int run(D* l, D* u, int ns, const int* seed, int how, long long cap, long long* out) { vector<int> q(seed, seed + ns); vector<char> inq(m, 0); deque<int> R; if (ns == 0) for (int r = 0; r < m; r++) { inq[r] = 1; R.push_back(r); } if (ns == 0) for (int j = 0; j < n; j++) if (l[j] == u[j] || !byc[j].empty()) q.push_back(j);
  work = 0; memset(found, 0, sizeof found); long long wv = 0; int ok = 1; for (int it = 0; it < 20; it++) { if (!base(l, u, q, inq, R, how == 3, cap)) { ok = 0; break; } if (!how) break; vector<int> z; long long w = work; bool g = vi(l, u, z, 0, how == 1 ? m - 1 : m, how == 3, cap); if (g && how == 3) g = vi(l, u, z, 0, m, 0, cap); wv += work - w; if (!g) { ok = 0; break; } if (z.empty()) break; q = z; }
  out[0] = work; out[1] = wv; out[2] = found[0]; out[3] = found[1]; return ok; }
