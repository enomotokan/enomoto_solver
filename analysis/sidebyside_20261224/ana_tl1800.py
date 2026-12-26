"""制限時間を延ばすと 4T の比がどう変わるかの見積もり (HEAD5 12-25、Ei45): python ana_tl1800.py → 標準出力。
- 600 秒の表: summ.py と同じ規則で res_*.jsonl (上限 600 秒の行だけ) から標本の問題 (無作為の順の続き) を取る。4T の def_t4 / highs_t4 だけを見る。
- 延ばした制限 T (900・1200・1800 秒) で、問題を 3 つに分ける。
  (a) 両方 600 秒以内に解けた: 秒は変わらない。
  (b) 片方だけ解けた: 解けなかった側が 600〜T 秒のどこで解けるかは測っていないので、2 つの端で数える。
      下の端 = 600 秒のまま (T までに解けない、秒は T に延びる)、上の端 = 600 秒を過ぎてすぐ解ける (秒 600)。解けた数も 2 つの端。
  (c) 両方時間切れ: res_tl1800_*.jsonl (Ei45・GGo5) の標本 (600 秒で両方時間切れの問題から HEAD5 が無作為に選んだもの) の比と解けた割合を、(c) の問題数に引き伸ばす。
- 比は def / highs の (秒 + 10) の相乗平均 (時間切れは T 秒)。区間は (a)(b) の問題と (c) の標本をそれぞれ引き直す bootstrap の 95%。"""
import collections, glob, json, math, random
from pathlib import Path
D = Path(__file__).resolve().parent
SH = 10.0
ORDER = json.loads((D / "shards.json").read_text())["order"]
ARMS = ["def_t1", "highs_t1", "def_t4", "highs_t4"]
def st(r):
    s = str(r["result"].get("status") or "").lower()
    return "time_limit" if s == "time limit reached" else s
# 600 秒の表 (summ.py と同じ組の選び方・標本の取り方)
byb, bseq = collections.defaultdict(dict), []
for g in sorted(glob.glob(str(D / "res_*.jsonl"))):
    for l in Path(g).read_text().splitlines():
        if not l.strip(): continue
        r = json.loads(l)
        if r.get("tl", 600) != 600: continue
        if st(r) in ("crash", "fetch_error") and r["result"].get("returncode") != -9: continue
        byb[(r["problem"], r.get("boot"))][r["cfg"]] = r
        if r.get("boot") not in bseq: bseq.append(r.get("boot"))
G = {}
for (p, b), g in byb.items():
    if all(a in g for a in ARMS) and (p not in G or bseq.index(b) > bseq.index(G[p][0])): G[p] = (b, g)
STARTS = [0, 60, 120, 180]; done = []
for k, s0 in enumerate(STARTS):
    s1 = STARTS[k + 1] if k + 1 < len(STARTS) else len(ORDER)
    for p in ORDER[s0:s1]:
        if p not in G: break
        done.append(p)
def sol(r, T): return st(r) in ("optimal", "infeasible") and (r["result"].get("time") or 0) <= T
def sec(r, T): return min(r["result"].get("time") or T, T) if sol(r, T) else T
A, B, C = [], [], []  # (a)・(b)・(c) の問題
for p in done:
    g = G[p][1]; d, h = g["def_t4"], g["highs_t4"]
    sd, shh = sol(d, 600), sol(h, 600)
    (A if sd and shh else B if sd or shh else C).append((p, d, h))
# (c) の標本 (1800 秒)
S = {}
for l in [l for g in sorted(glob.glob(str(D / "res_tl1800_*.jsonl"))) for l in Path(g).read_text().splitlines() if l.strip()]:  # Ei45 (1〜10 問目) と GGo5 (11〜16 問目)
    r = json.loads(l); S.setdefault(r["problem"], {})[r["cfg"]] = r
S = {p: g for p, g in S.items() if "def_t4" in g and "highs_t4" in g}
print(f"600 秒の標本 {len(done)} 問 (4T): 両方解けた {len(A)}、片方だけ {len(B)}、両方時間切れ {len(C)}。1800 秒の標本 {len(S)} 問: {sorted(S)}")
lr = lambda a, b: math.log(a + SH) - math.log(b + SH)
FLOOR = [0.0]  # (c) の標本の秒の下限 (補正: 600。600 秒の回では両方時間切れだったので、それより早く解けたのは 4T の回ごとの揺れとみなす)
def sc(r, T):
    t = r["result"].get("time") or T
    return sol(r, T) and max(t, FLOOR[0]) <= T, (min(max(t, FLOOR[0]), T) if sol(r, T) and max(t, FLOOR[0]) <= T else T)
def est(T, rng=None):
    a = A if rng is None else rng.choices(A, k=len(A)); b = B if rng is None else rng.choices(B, k=len(B))
    s = list(S.values()) if rng is None else rng.choices(list(S.values()), k=len(S))
    out = {}
    for end in ("lo", "hi"):
        v, nd, nh = [], 0, 0
        for _, d, h in a: v.append(lr(sec(d, 600), sec(h, 600))); nd += 1; nh += 1
        for _, d, h in b:
            # 解けなかった側の秒: lo = T (T まで解けない)、hi = 600 (600 秒を過ぎてすぐ解ける)
            td = sec(d, 600) if sol(d, 600) else (T if end == "lo" else 600.0)
            th = sec(h, 600) if sol(h, 600) else (T if end == "lo" else 600.0)
            v.append(lr(td, th)); nd += sol(d, 600) or end == "hi"; nh += sol(h, 600) or end == "hi"
        if s:
            cm = sum(lr(sc(g["def_t4"], T)[1], sc(g["highs_t4"], T)[1]) for g in s) / len(s)
            fd = sum(sc(g["def_t4"], T)[0] for g in s) / len(s); fh = sum(sc(g["highs_t4"], T)[0] for g in s) / len(s)
        else:
            cm, fd, fh = 0.0, 0.0, 0.0
        n = len(v) + len(C)
        out[end] = (math.exp((sum(v) + len(C) * cm) / n), nd + len(C) * fd, nh + len(C) * fh, n)
    return out
for fl, title in ((0.0, "補正なし (1800 秒の回の秒をそのまま使う)"), (600.001, "補正あり (標本で 600 秒より前に解けた回は 600 秒で解けたとみなす。600 秒の回では両方時間切れだったため)")):
  FLOOR[0] = fl; print(f"\n== {title}")
  for T in (600, 900, 1200, 1800):
      e = est(T); rng = random.Random(1); bs = [est(T, rng) for _ in range(2000)]
      def q(end, i): x = sorted(b[end][i] for b in bs); return x[50], x[1949]
      for end, name in (("lo", "下の端 (片方だけの問題は延ばしても解けない)"), ("hi", "上の端 (片方だけの問題は 600 秒を過ぎてすぐ解ける)")):
          r, nd, nh, n = e[end]
          print(f"T {T:4d} 秒 {name}: 比 当方/HiGHS {r:.3f} [{q(end, 0)[0]:.3f}, {q(end, 0)[1]:.3f}] ({n} 問)、解けた数 当方 {nd:.1f} [{q(end, 1)[0]:.1f}, {q(end, 1)[1]:.1f}]・HiGHS {nh:.1f} [{q(end, 2)[0]:.1f}, {q(end, 2)[1]:.1f}]")
print("\n1800 秒の標本の問題ごと (状態 秒 目的値 下界 最大 RSS MB):")
for p, g in S.items():
    print(" ", p, " | ".join(f"{a} {st(g[a])} {g[a]['result'].get('time') or 0:.0f} {g[a]['result'].get('objective')} {g[a]['result'].get('bound')} {g[a].get('max_rss_mb', 0):.0f}" for a in ("def_t4", "highs_t4")))
for T in (900, 1200, 1800):
    print(f"600 秒を過ぎて T={T} までに解けた (標本 {len(S)} 問): 当方 {sum(sol(g['def_t4'], T) for g in S.values())}、HiGHS {sum(sol(g['highs_t4'], T) for g in S.values())}")
