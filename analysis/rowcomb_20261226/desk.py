"""机上: 打ち消し合う行を前もって結合した伝播専用の行が、元の行の伝播の不動点の後にさらに何を締めるか (HEAD5 の 2026-12-26 の依頼、利用者の案)。
python3 desk.py 問題 [覚えるダイブ数] [試すダイブ数] [種] [秒の上限] → desk.jsonl に 1 行
前処理の前の行で、LP の値に寄せた無作為なダイブ。各節点: 1 列固定 → 元の行の伝播 (不動点) → 腕ごとに「元の行 + 腕の行」で不動点 → LP。
腕 (行の非零の合計は、どれも元の行列の非零まで。新しい決め打ちの値を置かないため):
  pre  : 案 1。(打ち消しで上がる最小活動量) ÷ (足した後の行の余裕) の大きい順。値が上がる限り行を足し続ける (長さの上限なし)
  chain: 等式の鎖の足し上げ (../csched_20261225/mkchain.py と同じ考え、つなぎの列 = 0-1 でなく等式にちょうど 2 回)。長さの上限なし
  learn: 案 2。覚えるダイブで「LP は不能、伝播は気づかない」節点の Farkas の重みから、打ち消し合う行の組を数え、2 度以上出た組を多い順
  prea・chaina: pre・chain の候補を予算を元の行列の非零の 20 倍に広げて (強化の腕は作らない)。選び方の弱さと予算の足りなさを分けるため
  proof: 参考。覚えるダイブの Farkas の証明を 1 本丸ごと (PROOF_POOL にあたる)
  pagg : 参考。PROPAGG の選び方 (幅が最大の列、一番短い相手、段の上限 6)。丸め (CMIR) はしない
係数強化 (利用者の発案、2026-12-26): 腕の名前の後ろに付ける。
  +t : 0-1 列の係数の締め (置き換え)。1 本の伝播は理屈の上で変わらないはず (変わらないことの確かめ)
  +g : 整数列だけの行の公約数の丸め (置き換え、+t の後)
  +m : +g に、MIR の行 (1 本につき、余裕 ÷ 最大の係数 が最も小さい δ の 1 本) を足す
  pres: 案 1 と同じ選び方で、足すたびに +t・+g をかけてから次の相手を選ぶ (結合の材料としての効き)
  conf: 行ごとの「同時に成り立たない 2 リテラル」の数。new1 = 元の行 1 本からは出ない、newp = 1 つを固めた元の行の伝播でも出ない (手元の抜き取り)、
        newx = newp のうち「連続列だけが打ち消し合う 2 行」(PAIRROW の守備範囲) でない行から出たもの。実際の衝突グラフそのものではなく、その代わりの見積もり
  expl: 同じ行の +t の前後がどちらも行き止まりと言った節点で、説明に要る境界の数の合計 [前, 後, 回数]
環境変数 DESK_PRE=1 で HiGHS の前処理の後の行を使う。xcut = 締めた境界が節点の LP の解を切った節点の数 (切らない締めは LP が既に知っている)
数え: 元の伝播の後にさらに締めた境界の数 (整数列・全体)、行き止まりの数、行を見た非零の数。覚えるダイブと試すダイブは分ける。"""
import sys, os, json, time, random
import numpy as np, highspy
from pathlib import Path
from collections import defaultdict
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / "scripts"))
import run_miplib_benchmark as rb
# DESK_PD=置き場所: dumpconf.py が書いた当方の前処理の後の行 (<問題>.pre3.mps) と衝突の表 (<問題>.edges) を使い、2 文字の衝突だけを比べて confcmp.jsonl に書く
PD = os.environ.get("DESK_PD")
P = sys.argv[1]; NL, NT, SEED, TL = [int(x) for x in (sys.argv[2:] + ["20", "20", "1", "600"][len(sys.argv) - 2:])]
T0 = time.time(); left = lambda: TL - (time.time() - T0)
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.readModel(f"{PD}/{P}.pre3.mps" if PD else str(rb.fetch(P, ROOT / ".miplib_cache")))
PRE = os.environ.get("DESK_PRE") == "1"  # 1: HiGHS の前処理の後の行で数える (前処理で済む分を除く)。出力は desk_pre.jsonl
if PRE: h.presolve(); PLP = h.getPresolvedLp(); h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.passModel(PLP)
lp = h.getLp(); n, m = lp.num_col_, lp.num_row_; A = lp.a_matrix_; st, ix, va = map(np.array, (A.start_, A.index_, A.value_))
LO, UP, RL, RU = (np.array(x, float) for x in (lp.col_lower_, lp.col_upper_, lp.row_lower_, lp.row_upper_)); INF = 1e20
for a in (LO, UP, RL, RU): a[a <= -INF] = -np.inf; a[a >= INF] = np.inf
INT = np.array([int(x) == 1 for x in lp.integrality_]) if len(lp.integrality_) else np.zeros(n, bool)
cc = np.repeat(np.arange(n), np.diff(st)); o = np.lexsort((cc, ix)); C0, V0 = cc[o], va[o]; S0 = np.searchsorted(ix[o], np.arange(m + 1))
NNZ = len(va); rowd = [dict(zip(C0[S0[i]:S0[i + 1]].tolist(), V0[S0[i]:S0[i + 1]].tolist())) for i in range(m)]

class Rows:
    """行の束 (l <= a x <= u) の境界の伝播。回ごとに全部の行をまとめて見る (Jacobi)"""
    def __init__(s, R, L, U):
        s.k = len(R); s.r = np.repeat(np.arange(s.k), [len(x) for x in R]) if s.k else np.zeros(0, int)
        s.c = np.array([j for x in R for j in x], int); s.v = np.array([a for x in R for a in x.values()], float)
        s.l, s.u = np.array(L, float), np.array(U, float); s.nnz = len(s.c)
    def step(s, lo, up):
        """1 回。返り値 False = 矛盾。lo・up を書き換える"""
        if not s.k: return True
        pos = s.v > 0; a = np.where(pos, lo[s.c], up[s.c]) * s.v; b = np.where(pos, up[s.c], lo[s.c]) * s.v
        fa, fb = np.isfinite(a), np.isfinite(b); k = s.k
        mn, mx = np.bincount(s.r, np.where(fa, a, 0), k), np.bincount(s.r, np.where(fb, b, 0), k); ia, ib = np.bincount(s.r, ~fa, k), np.bincount(s.r, ~fb, k)
        tol = 1e-6 * np.maximum(1, np.minimum(np.abs(np.where(np.isfinite(s.u), s.u, 0)) + np.abs(mn), 1e12)); tol2 = 1e-6 * np.maximum(1, np.minimum(np.abs(np.where(np.isfinite(s.l), s.l, 0)) + np.abs(mx), 1e12))
        if ((ia == 0) & (mn > s.u + tol)).any() or ((ib == 0) & (mx < s.l - tol2)).any(): return False
        ra = np.where(ia[s.r] - ~fa == 0, mn[s.r] - np.where(fa, a, 0), -np.inf); rb_ = np.where(ib[s.r] - ~fb == 0, mx[s.r] - np.where(fb, b, 0), np.inf)
        with np.errstate(invalid="ignore"):
            q1 = (s.u[s.r] - ra) / s.v; q2 = (s.l[s.r] - rb_) / s.v
        nu = np.where(pos, q1, q2); nl = np.where(pos, q2, q1); nu = np.where(np.isnan(nu), np.inf, nu); nl = np.where(np.isnan(nl), -np.inf, nl)
        I = INT[s.c]; nu = np.where(I, np.floor(nu + 1e-6), nu + 1e-7 * np.maximum(1, np.abs(nu))); nl = np.where(I, np.ceil(nl - 1e-6), nl - 1e-7 * np.maximum(1, np.abs(nl)))
        NU, NL_ = up.copy(), lo.copy(); np.minimum.at(NU, s.c, nu); np.maximum.at(NL_, s.c, nl)
        # 連続列は幅が 1e-3 倍以上縮むときだけ (細かい締めの繰り返しを数えない)
        w = np.where(np.isfinite(up - lo), up - lo, np.inf)
        with np.errstate(invalid="ignore"):
            gu = (NU < up - 1e-6) & (INT | ~np.isfinite(up) | (up - NU > 1e-3 * w)); gl = (NL_ > lo + 1e-6) & (INT | ~np.isfinite(lo) | (NL_ - lo > 1e-3 * w))
        up[gu] = NU[gu]; lo[gl] = NL_[gl]
        if (lo > up + 1e-6 * np.maximum(1, np.abs(up))).any(): return False
        np.minimum(lo, up, out=lo); return True

BASE = Rows(rowd, RL, RU)
def fixpoint(sets, lo, up, cap=200):
    """返り値 (実行可能か, 見た非零)。lo・up を書き換える"""
    w = 0
    for _ in range(cap):
        a, b = lo.copy(), up.copy()
        for s in sets:
            w += s.nnz
            if not s.step(lo, up): return False, w
        if (a == lo).all() and (b == up).all(): break
    return True, w
lo0, up0 = LO.copy(), UP.copy(); ok, _ = fixpoint([BASE], lo0, up0); assert ok, "根で矛盾"
W0 = up0 - lo0

# --- 行の組み合わせ: 重みつきの元の行 {i: w}。w > 0 なら上側、w < 0 なら下側 (等式は両方) を使い、a x <= rhs にする
def side(i, s): return RU[i] if s > 0 else -RL[i]
def comb(ws):
    v = {}; rhs = 0.0
    for i, w in ws.items():
        rhs += abs(w) * side(i, w)
        for j, a in rowd[i].items(): v[j] = v.get(j, 0.0) + w * a
    big = max(abs(x) for x in v.values()); return {j: a for j, a in v.items() if abs(a) > 1e-9 * big}, rhs
def minact(v): return sum(a * (lo0[j] if a > 0 else up0[j]) for j, a in v.items())
def slack(v, rhs): return rhs - minact(v)
colr = defaultdict(list)
for i in range(m):
    for j, a in rowd[i].items(): colr[j].append(i)

def pick(C, cap=NNZ):
    """(点数, 行, 右辺) の列から、平行・重複を除き、非零の合計が元の行列まで。点数の大きい順"""
    C.sort(key=lambda t: -t[0]); out, seen, nz = [], set(), 0
    for sc, v, rhs, *src in C:
        if len(v) < 1 or not np.isfinite(rhs): continue
        big = max(abs(a) for a in v.values()); key = tuple(sorted((j, round(a / big, 9)) for j, a in v.items()))
        if key in seen: continue
        if nz + len(v) > cap: break
        seen.add(key); nz += len(v); out.append((v, rhs, src[0] if src else None))
    return mk(out)
def mk(out):
    R = Rows([t[0] for t in out], [-np.inf] * len(out), [t[1] for t in out]); R.raw = out; return R

# --- 係数強化 (根の大域の境界 lo0・up0 だけを使う。大域で正しい)
BIN = INT & (lo0 == 0) & (up0 == 1)
def tighten(v, b):
    """0-1 列: 最大活動量 M が b を越え、M − |a| < b なら、|a| を M − b まで縮める (a > 0 なら b も同じだけ下げる)"""
    v = dict(v); M = sum(a * (up0[j] if a > 0 else lo0[j]) for j, a in v.items())
    if not np.isfinite(M) or M <= b + 1e-9 * max(1, abs(b)): return v, b
    for j in sorted(v, key=lambda j: -abs(v[j])):
        a = v[j]
        if not BIN[j]: continue
        d = b - (M - abs(a))  # その列を外したときの余り
        if d <= 1e-7 * max(1, abs(b)): continue
        if a > 0: v[j] = a - d; b -= d; M -= d
        else: v[j] = a + d
        if a < 0: pass  # 最大活動量は下限 0 の側なので変わらない
        if abs(v[j]) < 1e-9 * max(1, abs(a)): v.pop(j)
    return v, b
def gcdr(v, b):
    """整数列だけの行: 整数の倍率 (最小の係数で割って 1000 倍まで) で整数にし、公約数で割って右辺を切り捨てる"""
    if not v or not all(INT[j] for j in v): return v, b
    a = np.array(list(v.values())); mn = np.abs(a).min()
    for k in range(1, 1001):
        q = a / mn * k
        if np.abs(q - np.round(q)).max() < 1e-7 * max(1, np.abs(q).max() * 1e-3): break
    else: return v, b
    q = np.round(q).astype(object); g = 0
    for x in q: g = np.gcd(g, int(abs(x)))
    return {j: float(int(x) // int(g)) for j, x in zip(v, q)}, float(np.floor(b / mn * k / float(g) + 1e-6))
def mir(v, b):
    """境界を入れ替えて MIR。整数列は (全部下限) と (正の係数を上限で裏返す) の 2 通り、連続列は最小活動量の側で消せるものは消す"""
    best = None; b0 = b; cont = {}; iv = {}
    for j, a in v.items():
        if INT[j]:
            if not np.isfinite(lo0[j]) and not np.isfinite(up0[j]): return None
            iv[j] = a
        elif a > 0 and np.isfinite(lo0[j]): b0 -= a * lo0[j]
        elif a < 0 and np.isfinite(up0[j]): b0 -= a * up0[j]
        elif a < 0 and np.isfinite(lo0[j]): b0 -= a * lo0[j]; cont[j] = a
        else: return None
    if not iv: return None
    for flip in (0, 1):
        b1 = b0; w = {}
        for j, a in iv.items():
            u = (flip and a > 0 and np.isfinite(up0[j])) or not np.isfinite(lo0[j])
            b1 -= a * (up0[j] if u else lo0[j]); w[j] = (-a if u else a, u)
        for dl in sorted({round(abs(a), 12) for a, _ in w.values()}, reverse=True)[:10]:
            f0 = b1 / dl - np.floor(b1 / dl)
            if not 0.01 < f0 < 0.99: continue
            y = {}; r = float(np.floor(b1 / dl))
            for j, (a, u) in w.items():
                d = a / dl; fl = np.floor(d + 1e-9); c = fl + max(0.0, d - fl - f0) / (1 - f0)
                if abs(c) < 1e-9: continue
                if u: y[j] = -c; r -= c * up0[j]
                else: y[j] = c; r += c * lo0[j]
            for j, a in cont.items(): y[j] = a / (dl * (1 - f0)); r += y[j] * lo0[j]
            if not y: continue
            r += 1e-7 * max(1, abs(r)); sl = slack(y, r)
            if not np.isfinite(sl): continue
            q = sl / max(abs(a) for a in y.values())
            if best is None or q < best[0]: best = (q, y, r)
    return best and best[1:]
def lits2(v, b, lim=200000):
    """同時に成り立たない 2 リテラル (列, 値) の組"""
    ma = minact(v)
    if not np.isfinite(ma): return set()
    q = sorted(((abs(a), (j, int(a > 0))) for j, a in v.items() if BIN[j]), reverse=True); o = set(); sl = b - ma + 1e-6 * max(1, abs(b))
    for i in range(len(q)):
        if i + 1 >= len(q) or q[i][0] + q[i + 1][0] <= sl: break
        for k in range(i + 1, len(q)):
            if q[i][0] + q[k][0] <= sl: break
            o.add((min(q[i][1], q[k][1]), max(q[i][1], q[k][1])))
            if len(o) >= lim: return o
    return o
def expl(v, b, lo, up):
    """行 v x <= b が今の境界で矛盾するときに要る、根から動いた境界の数 (大きい順に取る)"""
    ma = minact(v); d = sorted((a * ((lo[j] - lo0[j]) if a > 0 else (up[j] - up0[j])) for j, a in v.items()), reverse=True); k = 0
    if not np.isfinite(ma): return None
    for x in d:
        if ma > b + 1e-6 * max(1, abs(b)): return k
        ma += x; k += 1
    return k if ma > b + 1e-6 * max(1, abs(b)) else None

def arm_pre(tmax, strong=False):
    """案 1: 行 (と向き) から始め、点数 = 打ち消しで上がる最小活動量の合計 / 余裕 を最も上げる相手を足し続ける。上がらなくなったら止め、途中の行を全部候補にする"""
    t = time.time(); C = []; order = [(i, s) for i in range(m) for s in (1.0, -1.0) if np.isfinite(side(i, s))]; random.Random(SEED).shuffle(order); done = 0
    for i, s in order:
        if time.time() - t > tmax: break
        done += 1; v, rhs = dict((j, s * a) for j, a in rowd[i].items()), side(i, s); used = {i}; gain = 0.0; cur = 0.0; conly = True; ms = minact(v)
        if not np.isfinite(ms) and sum(not np.isfinite(W0[j]) for j in v) > 1: continue
        while True:
            best = None; cand = {}
            for j in sorted(v, key=lambda j: -abs(v[j]) * min(W0[j], 1e15))[:50]:
                if W0[j] <= 0: continue
                for k in colr[j][:200]:
                    if k in used or (k, j) in cand: continue
                    w = -v[j] / rowd[k][j]
                    if np.isfinite(side(k, w)) and 1e-4 < abs(w) < 1e4: cand[k, j] = w
            for (k, _), w in list(cand.items())[:400]:
                g = sum(min(abs(v[q]), abs(w * a)) * W0[q] for q, a in rowd[k].items() if q in v and v[q] * w * a < 0)
                if not g > 0: continue
                nv = dict(v)
                for q, a in rowd[k].items():
                    y = nv.get(q, 0.0) + w * a
                    if abs(y) <= 1e-9 * abs(w * a): nv.pop(q, None)
                    else: nv[q] = y
                r = rhs + abs(w) * side(k, w); sl = slack(nv, r)
                if not nv or not np.isfinite(sl): continue
                sc = (gain + g) / max(sl, 1e-9 * max(1, abs(r)))
                if best is None or sc > best[0]: best = (sc, k, nv, r, gain + g, conly and not any(INT[q] and v[q] * w * a < 0 for q, a in rowd[k].items() if q in v and W0[q] > 0))
            if best is None or best[0] <= cur: break
            cur, k, v, rhs, gain, conly = best; used.add(k)
            if strong: v, rhs = gcdr(*tighten(v, rhs))
            if not v: break
            C.append((cur, dict(v), rhs, (len(used) == 2) + (conly and len(used) == 2)))
            if len(v) > NNZ or time.time() - t > tmax: break
    return pick(C), dict(starts=done, all_starts=len(order), cands=len(C)), None if strong else pick(C, 20 * NNZ)

def arm_chain():
    B = INT & (LO == 0) & (UP == 1); eq = RL == RU; ne = np.zeros(n)
    for i in np.nonzero(eq)[0]:
        for j in rowd[i]: ne[j] += 1
    link = ~B & (ne == 2) & (W0 > 0); row = {i: [j for j in rowd[i] if link[j]] for i in np.nonzero(eq)[0].tolist()}; row = {i: l for i, l in row.items() if 1 <= len(l) <= 2}
    e = defaultdict(list); adj = defaultdict(list); C = []
    for i, l in row.items():
        for j in l: e[j].append(i)
    for j, q in e.items():
        if len(q) == 2: adj[q[0]].append((q[1], j)); adj[q[1]].append((q[0], j))
    seen = set(); nc = 0
    for i in sorted(row, key=lambda i: len(adj[i])):
        if i in seen: continue
        seen.add(i); v, rhs, cur, L = dict(rowd[i]), RU[i], i, 1
        while True:
            nx = [(k, j) for k, j in adj[cur] if k not in seen]
            if not nx: break
            cur, j = nx[0]; seen.add(cur); w = -v[j] / rowd[cur][j]; L += 1
            for q, a in rowd[cur].items():
                y = v.get(q, 0.0) + w * a
                if abs(y) <= 1e-9 * abs(w * a): v.pop(q, None)
                else: v[q] = y
            rhs += w * RU[cur]
            for s in (1.0, -1.0): C.append((L, {q: s * a for q, a in v.items()}, s * rhs))
        nc += L >= 3
    # 長い順に非零の予算まで
    return pick(C), dict(chains=nc, cands=len(C)), pick(C, 20 * NNZ)

def arm_pagg():
    C = []
    for i in range(min(m, 1000)):
        s = 1.0 if np.isfinite(RU[i]) else -1.0
        if len(rowd[i]) < 2 or len(rowd[i]) > 500 or not np.isfinite(side(i, s)): continue
        v, rhs, used = {j: s * a for j, a in rowd[i].items()}, side(i, s), {i}; ws = [1.0]
        for _ in range(6):
            j = max((j for j in v if W0[j] > 0), key=lambda j: abs(v[j]) * W0[j], default=None)
            if j is None: break
            k = min((k for k in colr[j] if k not in used and len(rowd[k]) <= 500 and np.isfinite(side(k, -v[j] / rowd[k][j]))), key=lambda k: len(rowd[k]), default=None)
            if k is None: break
            w = -v[j] / rowd[k][j]; ws.append(abs(w))
            if max(ws) / min(ws) > 1e4: break
            used.add(k); rhs += abs(w) * side(k, w)
            for q, a in rowd[k].items():
                y = v.get(q, 0.0) + w * a
                if q == j or abs(y) <= 1e-9 * abs(w * a): v.pop(q, None)
                else: v[q] = y
            if v: C.append((-len(C), dict(v), rhs))
    return pick(C), dict(cands=len(C))

for j in range(n): h.changeColIntegrality(j, highspy.HighsVarType.kContinuous)
h.setOptionValue("presolve", "off"); h.setOptionValue("solver", "simplex")
allc = np.arange(n, dtype=np.int32)
def lpsolve(lo, up):
    """('ok', x) / ('inf', y) / ('?', None)"""
    h.changeColsBounds(n, allc, np.where(np.isfinite(lo), lo, -highspy.kHighsInf), np.where(np.isfinite(up), up, highspy.kHighsInf))
    h.setOptionValue("time_limit", h.getRunTime() + max(1.0, min(left(), 60.0))); h.run(); s = h.getModelStatus()
    if s == highspy.HighsModelStatus.kOptimal: return "ok", np.array(h.getSolution().col_value)
    if s == highspy.HighsModelStatus.kInfeasible:
        r = h.getDualRay(); return "inf", (np.array(r[2]) if r[1] else None)
    return "?", None
def dives(cnt, rng, visit):
    """cnt 本のダイブ。visit(lo, up, 深さ) → LP の結果を後で受け取る関数"""
    s, x0 = lpsolve(lo0, up0)
    if s != "ok": return 0
    for q in range(cnt):
        lo, up, x = lo0.copy(), up0.copy(), x0
        for dep in range(1, 10**6):
            if left() < 0: return q
            fr = np.nonzero(INT & (up - lo > 0.5))[0]
            if not len(fr): break
            f = np.abs(x[fr] - np.round(x[fr])) > 1e-6; pool = fr[f] if f.any() else fr
            j = int(pool[rng.randrange(len(pool))]); fl = np.floor(x[j]); upb = rng.random() < x[j] - fl
            # 0-1 なら固定、一般整数なら分枝
            if upb: lo[j] = max(lo[j], min(fl + 1, up[j]))
            else: up[j] = min(up[j], max(fl, lo[j]))
            if not f.any(): lo[j] = up[j] = np.clip(np.round(x[j]), LO[j] if np.isfinite(LO[j]) else x[j], UP[j])
            ok, w = fixpoint([BASE], lo, up); 
            if not ok: visit(None, None, dep, w, None); break
            s, x = lpsolve(lo, up); visit(lo, up, dep, w, (s, x))
            if s != "ok": break
    return cnt

# --- 覚えるダイブ: LP だけが気づいた行き止まりの Farkas
rng = random.Random(SEED); pairs = defaultdict(lambda: [0, 0.0]); proofs = []; lst = dict(lp_only=0, noray=0)
def learn(lo, up, dep, w, r):
    if lo is None or r[0] != "inf": return
    lst["lp_only"] += 1
    if r[1] is None: lst["noray"] += 1; return
    y = r[1]; mx = np.abs(y).max()
    if mx <= 0: return
    # 向き: Σ y_i a_i x の範囲が行の範囲と矛盾する符号を選ぶ
    for sg in (1.0, -1.0):
        ws = {int(i): float(sg * y[i] / mx) for i in np.nonzero(np.abs(y) > 1e-7 * mx)[0]}
        if any(not np.isfinite(side(i, wi)) for i, wi in ws.items()): continue
        v, rhs = comb(ws); ma = sum(a * (lo[j] if a > 0 else up[j]) for j, a in v.items())
        if ma > rhs + 1e-9 * max(1, abs(rhs)): break
    else: lst["badray"] = lst.get("badray", 0) + 1; return
    proofs.append((v, rhs)); byc = defaultdict(list)
    for i, wi in ws.items():
        for j, a in rowd[i].items():
            if W0[j] > 0: byc[j].append((i, wi * a))
    got = defaultdict(float)
    for j, l in byc.items():
        if len(l) > 200: continue
        for a in range(len(l)):
            for b in range(a):
                if l[a][1] * l[b][1] < 0: got[min(l[a][0], l[b][0]), max(l[a][0], l[b][0])] += min(abs(l[a][1]), abs(l[b][1])) * min(W0[j], 1e15)
    for (i, k), g in got.items():
        q = pairs[i, k, float(f"{ws[k] / ws[i]:.6g}"), ws[i] > 0]; q[0] += 1; q[1] += g
TB = TL; TL = TB * 0.35; ql = dives(NL, rng, learn); TL = TB
def arm_learn():
    C = [(c * 1e6 + min(g, 1e5) / 1e5, *comb({i: (1.0 if pos else -1.0), k: (1.0 if pos else -1.0) * w})) for (i, k, w, pos), (c, g) in pairs.items() if c >= 2]
    return pick(C), dict(pairs=len(pairs), twice=len(C))
def arm_proof(): return pick([(t, v, r) for t, (v, r) in enumerate(proofs)]), {}
ARMS, info = {}, {}
for k, f in (("pre", lambda: arm_pre(max(10.0, 0.1 * TB))), ("pres", lambda: arm_pre(max(10.0, 0.1 * TB), True)), ("chain", arm_chain), ("learn", arm_learn), ("proof", arm_proof), ("pagg", arm_pagg)):
    t = time.time(); ARMS[k], info[k], *al = f(); info[k].update(rows=ARMS[k].k, nnz=ARMS[k].nnz, secs=round(time.time() - t, 1))
    if al and al[0]: ARMS[k + "a"] = al[0]; info[k + "a"] = dict(rows=al[0].k, nnz=al[0].nnz)

if PD:
    G = set(); IB = []; OKC = set(); skipped = 0; T1 = time.time()
    for l in open(f"{PD}/{P}.edges"):
        t = l.split()
        if t[0] == "E": G.add((int(t[1]), int(t[2])))
        elif t[0] == "C" and t[6] == "1" and float(t[4]) == 0 and float(t[5]) == 1: OKC.add(int(t[1]))  # 診断が組を書き出す列 (残った列で尺度 1)
        elif t[0] == "X" and t[1] == "edges_skipped": skipped = 1
        elif t[0] == "I": IB.append((2 * int(t[1]) + (1 - int(t[2])), int(t[3]), int(t[4]), float(t[5])))
    ea = np.array(list(G), int).reshape(-1, 2); ib = np.array(IB, float).reshape(-1, 4); il, ik, iu = (ib[:, q].astype(int) for q in range(3))
    code = lambda q: 2 * q[0] + (1 - q[1])  # 文字: 2j = (x_j = 1)、2j + 1 = (x_j = 0)
    # 表にない長い行の組: 行ごとの重みで直に見る (1 行の中の 2 文字が同時に成り立たないか)
    side_w = []
    for i in range(m):
        for sg in (1.0, -1.0):
            if not np.isfinite(side(i, sg)): continue
            v = {j: sg * a for j, a in rowd[i].items()}; ma = minact(v)
            if np.isfinite(ma): side_w.append(({code((j, int(a > 0))): abs(a) for j, a in v.items() if BIN[j]}, side(i, sg) - ma + 1e-6 * max(1, abs(side(i, sg)))))
    lit_r = defaultdict(list)
    for t, (w, _) in enumerate(side_w):
        for q in w: lit_r[q].append(t)
    def inrow(a, c):
        A, B = lit_r.get(a, ()), lit_r.get(c, ())
        if len(A) > len(B): a, c, A = c, a, B
        return any(c in side_w[t][0] and side_w[t][0][a] + side_w[t][0][c] > side_w[t][1] for t in A)
    PR2 = {}
    def forced(a, graph):
        """文字 a を仮定して行 (graph なら表と含意も) を不動点まで伝播。返り値: 偽になる文字の印 (矛盾なら None)"""
        if (a, graph) in PR2: return PR2[a, graph]
        lo, up = lo0.copy(), up0.copy(); lo[a // 2] = up[a // 2] = 1 - a % 2; ok = True
        while ok:
            ok, _ = fixpoint([BASE], lo, up)
            if not ok or not graph: break
            tr = np.zeros(2 * n, bool); tr[0::2] = BIN & (lo > 0.5); tr[1::2] = BIN & (up < 0.5); fa = np.concatenate([ea[tr[ea[:, 0]], 1], ea[tr[ea[:, 1]], 0]])
            l2, u2 = lo.copy(), up.copy(); u2[fa[fa % 2 == 0] // 2] = 0; l2[fa[fa % 2 == 1] // 2] = 1
            on = tr[il]; z = on & (iu == 1); np.minimum.at(u2, ik[z], ib[z, 3]); z = on & (iu == 0); np.maximum.at(l2, ik[z], ib[z, 3])
            if (l2 > u2 + 1e-6 * np.maximum(1, np.abs(u2))).any(): ok = False; break
            np.minimum(l2, u2, out=l2)
            if (l2 <= lo + 1e-9).all() and (u2 >= up - 1e-9).all(): break
            lo, up = l2, u2
        res = None
        if ok: fz = np.zeros(2 * n, bool); fz[0::2] = up < 0.5; fz[1::2] = lo > 0.5; res = np.packbits(fz)
        PR2[a, graph] = res; return res
    def drv(a, c, graph):
        for p, q in ((a, c), (c, a)):
            f = forced(p, graph)
            if f is None or f[q >> 3] >> (7 - (q & 7)) & 1: return True
        return False
    X0 = lpsolve(lo0, up0)[1]; val = lambda z: 0.0 if X0 is None else (X0[z // 2] if z % 2 == 0 else 1 - X0[z // 2])
    out = dict(p=P, m=m, n=n, x0=X0 is not None, graph=len(G), implied=len(IB), skipped=skipped, nbin=int(BIN.sum()), okbin=int(sum(BIN[j] for j in OKC)), arms={})
    NEW = defaultdict(set)
    BUD = float(os.environ.get("DESK_PDT", "300"))
    for k in ("pre", "pres", "pagg", "learn", "proof", "prea"):
        t = time.time(); L = {}; cutl = 0
        for v, b, pr in ARMS[k].raw:
            for a, c in lits2(v, b):
                a, c = sorted((code(a), code(c))); L[a, c] = max(L.get((a, c), 0), int(pr or 0))
            if len(L) > 3 * 10**6: cutl = 1; break
        q = dict(rows=ARMS[k].k, pairs=len(L), cut=cutl, unknown=0, not_table=0, not_row=0, two=0, probed=0, not_prop=0, not_prop_graph=0, npg_two=0)
        N = [(e, pr) for e, pr in L.items() if e not in G]; z = len(N); N = [t for t in N if t[0][0] // 2 in OKC and t[0][1] // 2 in OKC]; q["unknown"] = z - len(N); q["not_table"] = len(N); N = [(e, pr) for e, pr in N if not inrow(*e)]; q["not_row"] = len(N); q["two"] = sum(pr > 0 for _, pr in N)
        # viol = 根の LP の解 (カットの前) で 2 文字の和が 1 を越える組、maxv = 越える量の最大、rows_new = 表にない組を出した行の数
        vv = [val(a) + val(c) - 1 for (a, c), _ in N]; q["viol"] = sum(z > 1e-6 for z in vv); q["maxv"] = max(vv, default=0.0); NS = {e for e, _ in N}; q["rows_new"] = 0
        if len(NS) > 0:
            for v, b, _ in ARMS[k].raw:
                q["rows_new"] += any(tuple(sorted((code(a), code(c)))) in NS for a, c in lits2(v, b))
        for (a, c), _ in N: NEW[k].add((a, c))
        random.Random(SEED).shuffle(N)
        new = []
        for (a, c), pr in N:
            if time.time() - t > BUD: break
            q["probed"] += 1; q["not_prop"] += not drv(a, c, False); z = not drv(a, c, True); q["not_prop_graph"] += z; q["npg_two"] += z and pr > 0
            if z and len(new) < 5000: new.append((a, c))
        # 抜き取りの確かめ: 2 文字を固めた LP が不能か
        q["lp"] = [0, 0]; big = {}
        for a, c in new[:20]:
            lo, up = lo0.copy(), up0.copy()
            for z in (a, c): lo[z // 2] = up[z // 2] = 1 - z % 2
            st_ = lpsolve(lo, up)[0]; q["lp"][0] += st_ == "inf"; q["lp"][1] += st_ == "ok"
        q["cols"] = len({z // 2 for e in new for z in e}); q["ex"] = new[:3]
        q["secs"] = round(time.time() - t, 1); out["arms"][k] = q; print(P, k, q, flush=True)
    # クリークのカット: 表にない組 (両方の値が正) を種に、根の LP の解 (カットの前) の値の大きい文字から足して広げる。
    # clq[腕] = [試した種, 種の数, 重みが 1 を越えたクリーク, うち種の片方を外すと越えなくなるもの (= 新しい組が要る), 最大の重み]
    FR = sorted((q for j in range(n) if BIN[j] for q in (2 * j, 2 * j + 1) if val(q) > 1e-6), key=lambda q: -val(q)); old = {}; POS = {q: val(q) for q in FR}
    def adj(a, c):
        e = (a, c) if a < c else (c, a)
        if e not in old: old[e] = a // 2 != c // 2 and (e in G or inrow(*e))
        return old[e]
    def cliques(extra, tb):
        o = set(); need = set(); w = 0.0; t0 = time.time(); SD = sorted(((POS[a] + POS[c], a, c) for a, c in extra if a in POS and c in POS), reverse=True); done = 0; nb = defaultdict(set)
        for a, c in extra: nb[a].add(c); nb[c].add(a)
        for t, a, c in SD:
            if time.time() - t0 > tb: break
            done += 1; C = [a, c]
            for z in FR:
                if z != a and z != c and all(z in nb[y] or adj(z, y) for y in C): C.append(z); t += POS[z]
            w = max(w, t); key = tuple(sorted(C))
            if t > 1 + 1e-6:
                o.add(key)
                if t - max(POS[a], POS[c]) <= 1 + 1e-6: need.add(key)
        return [done, len(SD), len(o), len(need), round(float(w), 4)]
    out["clq"] = {k: cliques(z, 90) for k, z in NEW.items() if z}; print(P, "clq", out["clq"], flush=True)
    open(Path(__file__).with_name(os.environ.get("DESK_OUT", "confcmp.jsonl")), "a").write(json.dumps(out, default=float) + "\n"); sys.exit()
E1 = set()
for i in range(m):
    for sg in (1.0, -1.0):
        if np.isfinite(side(i, sg)) and len(E1) < 2 * 10**6: E1 |= lits2({j: sg * a for j, a in rowd[i].items()}, side(i, sg))
PRB = {}
def probed(a, b):
    """リテラル a を固めた元の行の伝播で b が否定されるか"""
    if a not in PRB:
        lo, up = lo0.copy(), up0.copy(); lo[a[0]] = up[a[0]] = a[1]; ok, _ = fixpoint([BASE], lo, up); PRB[a] = (ok, lo, up)
    ok, lo, up = PRB[a]; return not ok or (up[b[0]] < 0.5 if b[1] else lo[b[0]] > 0.5)
def conf(R, tb):
    t = time.time(); o = dict(rows2=0, pairs=0, new1=0, probed=0, newp=0, newx=0); seen = set()
    for v, b, pr in R.raw:
        if len(seen) > 2 * 10**6 or time.time() - t > 5 * tb: o["cut"] = 1; break
        L = lits2(v, b); o["rows2"] += bool(L); L -= seen; seen |= L; o["pairs"] += len(L)
        for a, c in L - E1:
            o["new1"] += 1
            if time.time() - t < tb:
                o["probed"] += 1
                if not probed(a, c) and not probed(c, a): o["newp"] += 1; o["newx"] += pr != 2
    return o
for k in list(ARMS):
    if k in ("prea", "chaina"): continue
    R = ARMS[k].raw; t = [(*tighten(v, b), q) for v, b, q in R]; t = [x for x in t if x[0]]; g = [(*gcdr(v, b), q) for v, b, q in t]
    mm = [(*y, q) for v, b, q in R for y in (mir(v, b),) if y]
    nt = sum(a[0] != b[0] or a[1] != b[1] for a, b in zip(R, t)); ng = sum(len(a[0]) == len(b[0]) and slack(*b[:2]) / max(map(abs, b[0].values())) < slack(*a[:2]) / max(map(abs, a[0].values())) - 1e-6 for a, b in zip(t, g))
    info[k].update(tightened=nt, gcd_stronger=ng, mir=len(mm)); ARMS[k + "+t"], ARMS[k + "+g"], ARMS[k + "+m"] = mk(t), mk(g), mk(g + mm)
    if k != "proof" or R: info[k]["conf"] = {"raw": conf(ARMS[k], 0.01 * TB), "+t": conf(ARMS[k + "+t"], 0.01 * TB), "+m": conf(ARMS[k + "+m"], 0.01 * TB)}
# 正しさの確かめ: HiGHS の解 (20 秒) を、どの腕の行も切らないこと
hh = highspy.Highs(); hh.setOptionValue("output_flag", False); hh.setOptionValue("threads", 1); hh.setOptionValue("time_limit", 20.0); (hh.passModel(PLP) if PRE else hh.readModel(str(rb.fetch(P, ROOT / ".miplib_cache")))); hh.run()
xs = np.array(hh.getSolution().col_value) if hh.getInfo().primal_solution_status == 2 else None; cutoff = {}
if xs is not None:
    for k, R in ARMS.items():
        c = sum(sum(a * xs[j] for j, a in v.items()) > b + 1e-5 * max(1, abs(b), *(abs(a) for a in v.values())) for v, b, _ in R.raw)
        if c: cutoff[k] = int(c)

# 根で腕の行がすでに締める分 (前処理で 1 回得れば済む) は、節点の数えから引く。ROOT[k] = その後の境界
ROOT = {}; rootc = {}
for k, R in ARMS.items():
    a, b = lo0.copy(), up0.copy(); ok, _ = fixpoint([BASE, R], a, b); d = (a > lo0 + 1e-6).astype(int) + (b < up0 - 1e-6)
    rootc[k] = [int(ok), int(d.sum()), int(d[INT].sum())]; ROOT[k] = (a, b) if ok and d.any() else None
# --- 試すダイブ (種を変える)。中身が同じ腕は 1 度だけ走らせて結果を写す
SAME = {}; REP = {}
for k, R in ARMS.items():
    key = tuple((tuple(sorted(v.items())), b) for v, b, _ in R.raw); SAME[k] = REP.setdefault(key, k)
EX = {}
res = {k: dict(tight_int=0, tight=0, dead=0, nodes_hit=0, work=0) for k in ARMS}; base = dict(nodes=0, prop_dead=0, lp_dead=0, work=0); RT = {k: 0 for k in ARMS}
DV = [0]; FIRST = {}; END = {}  # FIRST[腕, ダイブ] = 腕が最初に行き止まりと言った深さ
def test(lo, up, dep, w, r):
    if dep == 1: DV[0] += 1
    END[DV[0]] = (dep, "prop" if lo is None else r[0])
    base["nodes"] += 1; base["work"] += w
    if lo is None: base["prop_dead"] += 1; return
    dead = r[0] == "inf"; base["lp_dead"] += dead
    for k, s in ARMS.items():
        if not s.k or SAME[k] != k: continue
        a, b = lo.copy(), up.copy(); q = res[k]
        ok = s.step(a, b); q["work"] += s.nnz  # まず腕の行だけを 1 回。何も出なければ終わり
        if ok and (a == lo).all() and (b == up).all(): continue
        if ok: ok, w2 = fixpoint([BASE, s], a, b); q["work"] += w2
        l1, u1 = lo, up
        if ROOT[k]:
            l1, u1 = np.maximum(lo, ROOT[k][0]), np.minimum(up, ROOT[k][1]); o1 = bool((l1 <= u1 + 1e-6).all())
            if o1: o1, _ = fixpoint([BASE], l1, u1)
            if not o1: q["dead_root"] = q.get("dead_root", 0) + 1; continue
            if ok and not ((a > l1 + 1e-6) | (b < u1 - 1e-6)).any(): continue
        q["nodes_hit"] += 1
        if not ok:
            q["dead"] += 1; FIRST.setdefault((k, DV[0]), dep)
            if k + "+t" in ARMS:
                for v, b, _ in s.raw:
                    e = expl(v, b, lo, up)
                    if e is not None:
                        e2 = expl(*tighten(v, b), lo, up); z = EX.setdefault(k, [0, 0, 0])
                        if e2 is not None: z[0] += e; z[1] += e2; z[2] += 1
            if r[0] == "ok": RT[k] += 1  # LP は実行可能と言った節点の行き止まり (整数の丸めの得。0 でなくてよい)
        else:
            if r[0] == "ok":  # 節点の LP の解を、新しい境界が切るか (根の分だけで切れるものは除く)
                x = r[1]; e = 1e-6 * np.maximum(1, np.abs(x)); c = ((x < a - e) & (x >= l1 - e)) | ((x > b + e) & (x <= u1 + e))
                q["xcut"] = q.get("xcut", 0) + bool(c.any()); q["xcutb"] = q.get("xcutb", 0) + int(c.sum())
            d = (a > l1 + 1e-6).astype(int) + (b < u1 - 1e-6); q["tight"] += int(d.sum()); q["tight_int"] += int(d[INT].sum())
qt = dives(NT, random.Random(SEED + 1000), test)
for k, q in SAME.items(): res[k], RT[k] = res[q], RT[q]
for k, s in ARMS.items():
    z = [(d, f, *END[d]) for (kk, d), f in FIRST.items() if kk == SAME[k]]
    # [行き止まりを見つけたダイブ, うち終わりの LP の行き止まりと同じ節点, それより前の節点, 省けた LP の数]
    res[k] = dict(res[k], dv=[len(z), sum(f == e for _, f, e, _ in z), sum(f < e for _, f, e, _ in z), sum(e - f + (t != "prop") for _, f, e, t in z)])
base["ends"] = {t: sum(q == t for _, q in END.values()) for t in ("prop", "inf", "ok", "?")}
out = dict(p=P, seed=SEED, m=m, n=n, nnz=NNZ, dives=[ql, qt], learn=lst, base=base, info=info, res=res, dead_lp_ok=RT, root=rootc, expl=EX, sol=xs is not None, cuts_solution=cutoff, secs=round(time.time() - T0, 1))
open(Path(__file__).with_name("desk_pre.jsonl" if PRE else "desk.jsonl"), "a").write(json.dumps(out, default=float) + "\n"); print(json.dumps(out, default=float))
