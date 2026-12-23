"""sweep_pre2.md の集計: 腕ごとに既定 (a_base) と比べる。python3 pre2_ana.py 腕 [腕 ...] [-v]
res_pre2?_*.jsonl (4 本並列・DYNCOUNT=1、道筋と解の数を見る) と res_pre2T*.jsonl (直列、時間比) を読む。
道筋が同じ = 状態・ノード数・最終の目的値と下界・暫定解の並び (値) がすべて同じ (時間切れどうしは暫定解の並びとノード数が時計で決まるので「時間切れ」に分ける)。"""
import ast, collections, glob, gzip, json, math, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
V = "-v" in sys.argv; arms = [a for a in sys.argv[1:] if a != "-v"]
def rd(pat):
    return {(r["tag"], r["problem"], r["seed"]): r for f in glob.glob(str(D / pat)) for r in map(json.loads, open(f))}
P, T = rd("res_pre2[ABD]_*.jsonl"), {(k[0][2:],) + k[1:]: r for k, r in rd("res_pre2T*.jsonl").items()}  # 直列の札は頭に T_ (ログの上書きを避ける)
def log(k):
    inc, dc, ck = [], {}, 0
    with gzip.open(D / f"logs/{k[0]}_{k[1]}_s{k[2]}_ours.log.gz", "rt", errors="replace") as f:
        for l in f:
            m = re.match(r"MIP: new incumbent (\S+) at node (\d+) \(([\d.]+)s\) \[(.*)\]", l)
            if m: inc.append((float(m[1]), int(m[2]), float(m[3]), m[4]))
            elif l.startswith("DYNPRE"): dc = ast.literal_eval(l[7:])
            elif l.startswith("POOLCNT") and '"clock":' in l: ck = int(re.search(r'"clock":(\d+)', l)[1])
    return inc, dc, ck
def path(r, inc):
    q = r["result"]; return (q["status"], q.get("nodes"), q.get("objective"), q.get("bound"), tuple((z, n) for z, n, _, _ in inc))
def gm(x, s=1.0): return math.exp(sum(math.log(b + s) - math.log(a + s) for a, b in x) / len(x)) if x else float("nan")
KEYS = ["RRC_RES", "SHIFTPROP_RES", "SHIFTPROP_FILL", "TREE_RR_COST", "LOCKS_N", "LOCKS_I", "CLIQUE_N", "CLIQUE_I", "VBOUNDS_N", "VBOUNDS_I"]
def tot(ks):
    s = collections.defaultdict(lambda: [0, 0, 0, 0])
    for k in ks:
        d = log(k)[1]
        for side in "ms":
            for n in KEYS:
                v = d.get(f"{side}:{n}")
                if v:
                    for i in range(4): s[side + ":" + n][i] += v[i]
    return s
for arm in arms:
    ks = sorted(k[1:] for k in P if k[0] == arm and ("a_base",) + k[1:] in P)
    cls = collections.Counter(); st = []; worse, better, first = [], [], []; tick = []; clk = []
    for p, sd in ks:
        a, b = ("a_base", p, sd), (arm, p, sd)
        ra, rb = P[a]["result"], P[b]["result"]; (ia, _, ca), (ib, _, cb) = log(a), log(b)
        both = ra["status"] == rb["status"] == "optimal"; same = path(P[a], ia) == path(P[b], ib)
        c = "同じ" if same else "変わる (両方最適)" if both else "両方時間切れ" if ra["status"] == rb["status"] else "状態が違う"
        cls[c] += 1
        if c == "状態が違う": st.append((p, sd, ra["status"], rb["status"], round(ra["time"]), round(rb["time"])))
        ga, gb = (ia[-1][0] if ia else math.inf), (ib[-1][0] if ib else math.inf)
        if not both and not same and ga != gb and not abs(ga - gb) <= 1e-6 * max(1, abs(ga)): (better if gb < ga else worse).append((p, sd, ga, gb))
        if ia and ib and not same: first.append((ia[0][2], ib[0][2]))
        if V and not same: print("  ", arm, p, sd, c, ra.get("nodes"), rb.get("nodes"), round(ra["time"], 1), round(rb["time"], 1), "最良", ia[-1][:3] if ia else None, ib[-1][:3] if ib else None)
        if both and ca and cb: clk.append((ca / 1e9, cb / 1e9, same))
        t = T.get(a), T.get(b)
        if same: tick.append((1, 1, p, sd, True))
        elif both and all(t): tick.append((t[0]["result"]["time"], t[1]["result"]["time"], p, sd, False))
    print(f"## {arm}: {len(ks)} 組 {dict(cls)}")
    ch = [x[:2] for x in tick if not x[4]]
    print(f"  直列の時間比 (両方最適で道筋の変わった {len(ch)} 組) {gm(ch):.4f}、道筋が同じ組も 1 と数えて ({len(tick)} 組) {gm([x[:2] for x in tick]) if tick else 0:.4f}、最初の解の時刻の比 {gm(first, 0.1):.3f} ({len(first)} 組)")
    cc = [x[:2] for x in clk if not x[2]]
    print(f"  手間の時計の比 (両方最適、+1 秒相当): 全 {len(clk)} 組 {gm([x[:2] for x in clk]):.4f}、道筋の変わった {len(cc)} 組 {gm(cc):.4f}")
    print("  状態が違う", st); print("  最良の解: 良い", better, "悪い", worse)
    A, B = tot([("a_base",) + k for k in ks]), tot([(arm,) + k for k in ks])
    for n in sorted(set(A) | set(B)):
        if A[n] != B[n] or V: print(f"  {n} [呼び出し, 成功, 手間 µs, 値] {A[n]} → {B[n]}")
