"""集計: python analysis/rcrow_20261208/summ.py [res.jsonl] → 標準出力 (Markdown)。analysis/lcgproof_20261207/summ.py の写しで、
腕を def・rc・A・Arc にし、rc は def と、Arc は A と比べる (比べる相手を BASE で決める)。
- 1 回ごと: 解く秒 T (解けなければ上限)、最適解が出た時刻 t* (暫定解の履歴で、既知の最適値 (solu.json) に着いた最初の時刻。
  既知の値がなければ、最適と言って終えた回の最後の値)、証明の秒 T − t* (解けなければ「上限まで」で打ち切り)。
- 診断 LCGPROOF の行 (0 番のスレッド) を t* で分け、前と後の差を出す: ノード、LP の下界で刈った数、実行不能で刈った数、
  学んだ節で刈った数 (lit_pruned)、LCG の印の付いた節が矛盾に使われた回数 (lcg_conf)・締めに使われた回数 (lcg_tight)、LCG の秒
  (取り分の LCG の秒 bank_secs + 専用スレッドの秒 lcgt_secs)。再スタートで数が戻ったら、前の求解の最後の値を足して通しの数にする。
- 閉じた理由: 根の下界 (closed the gap)・前処理の LCG (PRELCG round N: closed / infeasible)・LCG (LCGTHREAD: closed、ROOTLCG closed、
  終わりの行の root_dead)・木 (LP の下界と実行不能で刈り尽くした)。
- 腕ごとに def と比べる: 解けた数、ずらし 10 秒の幾何平均比 [95%]、証明の秒の幾何平均比 (両方が t* を持ち、両方解けた組)。
- 誤答: 既知の値との不一致、同じ組の def との最適値の不一致・最適と実行不能の衝突。"""
import collections, json, math, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
R = {}
for l in open(sys.argv[1] if len(sys.argv) > 1 else D / "res.jsonl"):
    if l.strip():
        r = json.loads(l); R[(r["problem"], r["cfg"], r["seed"])] = r
SOLU = {}
for f in (WT / "analysis/rel240c_20261204/solu.json", WT / "analysis/candp2_20261203/solu.json"):
    for k, v in json.loads(f.read_text()).items(): SOLU.setdefault(k, v)
def st(r): return str(r["result"].get("status") or "").lower()
def solved(r): return st(r) in ("optimal", "infeasible") and (r["result"].get("time") or 1e9) <= r["tl"] + 1e-6
def T(r): return min(r["result"]["time"], r["tl"]) if solved(r) else r["tl"]
def same(a, b, tol=1e-6): return abs(a - b) <= tol * max(1.0, abs(a), abs(b))


def topt(r):
    """最適解が出た時刻 (なければ None)。実行不能の回は 0 (証明だけ)"""
    if st(r) == "infeasible": return 0.0
    so = SOLU.get(r["problem"], {}); tr = r["result"].get("trace") or []
    v = so.get("value") if so.get("kind") == "opt" else (r["result"].get("objective") if st(r) == "optimal" else None)
    if v is None: return None
    return next((t for t, z in tr if same(z, v, 1e-7)), None)


KEYS = ["nodes", "prune_bound", "prune_infeas", "lit_pruned", "lcg_conf", "lcg_tight", "lcg_added", "bank_secs", "lcgt_secs"]


def snaps(r):
    """LCGPROOF の行を通しの数にした [(t, {数}), ...] と、終わりの行の root_dead・infeasible"""
    out, base, prev, end = [], dict.fromkeys(KEYS, 0.0), None, None
    for l in (r["result"].get("lcg") or {}).get("proof") or []:
        f = l.split()[3:]
        d = {f[i]: f[i + 1] for i in range(0, len(f) - 1, 2)}
        v = {k: float(d.get(k, 0)) for k in KEYS}
        if prev is not None and v["nodes"] < prev["nodes"]:  # 再スタート: 前の求解の最後の値を足す
            base = {k: base[k] + prev[k] for k in KEYS}
        prev = v
        out.append((float(d["t"]), {k: base[k] + v[k] for k in KEYS}))
        if l.split()[2] == "end": end = (d.get("root_dead") == "true", d.get("infeasible") == "true")
    return out, end


def split(r, t0):
    """t0 の前と後の差 (前 = 始めから t0 までの最後の行、後 = それから最後の行まで)"""
    ss, _ = snaps(r)
    if not ss: return None, None
    z = dict.fromkeys(KEYS, 0.0)
    a = max((s for s in ss if s[0] <= t0), key=lambda s: s[0], default=(0.0, z))[1]
    e = ss[-1][1]
    return a, {k: e[k] - a[k] for k in KEYS}


def reason(r):
    ls = (r["result"].get("lcg") or {}).get("lines") or []
    if not solved(r): return "未"
    if any(re.search(r"PRELCG round \d+: (closed|the problem is infeasible)", l) for l in ls): return "前処理の LCG"
    if any("closed the gap to the prune limit" in l for l in ls): return "根の下界"
    if any("LCGTHREAD: closed at" in l or re.search(r"ROOTLCG: .*closed true", l) for l in ls): return "LCG"
    _, end = snaps(r)
    if end and end[0] and not end[1]: return "LCG"
    if end and end[1]: return "伝播 (実行不能)"
    return "木"


bad = []
CF = sorted({c for (_, c, _) in R})
ARMS = [a for a in ("def", "rc", "A", "Arc") if any(c.startswith(a + "_") for c in CF)]
BASE = {"def": "def", "rc": "def", "A": "A", "Arc": "A"}
print("# LCG の証明役の計測の集計\n")
for th in ("t1", "t4"):
    print(f"## {th[1]}T\n")
    print("| 腕 (相手) | 組 | 解けた (相手 → 腕) | ずらし 10 秒の比 [95%] | 証明の秒の比 (組の数) | 閉じた理由 |")
    print("|---|---:|---|---|---|---|")
    for arm in ARMS:
        N = f"{arm}_{th}"
        B = f"{BASE[arm]}_{th}"
        keys = sorted({(p, s) for (p, c, s) in R if (p, N, s) in R and (p, B, s) in R})
        if not keys: continue
        byp = collections.defaultdict(list)
        for p, s in keys: byp[p].append(s)
        lg = [sum(math.log((T(R[(p, N, s)]) + 10) / (T(R[(p, B, s)]) + 10)) for s in ss) / len(ss) for p, ss in byp.items()]
        n = len(lg); m = sum(lg) / n
        h = 1.96 * (sum((x - m) ** 2 for x in lg) / (n - 1)) ** 0.5 / n ** 0.5 if n > 1 else float("nan")
        pl = []
        for p, s in keys:
            a, b = R[(p, N, s)], R[(p, B, s)]
            ta, tb = topt(a), topt(b)
            if ta is not None and tb is not None and solved(a) and solved(b):
                pl.append(math.log((T(a) - ta + 1) / (T(b) - tb + 1)))
        pr = f"{math.exp(sum(pl) / len(pl)):.3f} ({len(pl)})" if pl else "-"
        rc = collections.Counter(reason(R[(p, N, s)]) for p, s in keys)
        na = sum(solved(R[(p, N, s)]) for p, s in keys); nb = sum(solved(R[(p, B, s)]) for p, s in keys)
        print(f"| {arm} ({BASE[arm]}) | {len(keys)} | {nb} → {na} | {math.exp(m):.3f} [{math.exp(m - h):.3f}, {math.exp(m + h):.3f}] | {pr} | {', '.join(f'{k} {v}' for k, v in rc.most_common())} |")
        for p, s in keys:
            a, b = R[(p, N, s)], R[(p, B, s)]
            oa, ob = a["result"].get("objective"), b["result"].get("objective")
            if arm != BASE[arm] and st(a) == st(b) == "optimal" and oa is not None and ob is not None and not same(oa, ob): bad.append(f"{p} {N} 種{s}: {oa} 対 {B} {ob}")
            if arm != BASE[arm] and {st(a), st(b)} == {"optimal", "infeasible"}: bad.append(f"{p} {N} 種{s}: {st(a)} 対 {B} {st(b)}")
            so = SOLU.get(p)
            if so and so.get("kind") == "opt" and st(a) == "optimal" and oa is not None and not same(oa, so["value"]): bad.append(f"{p} {N} 種{s}: {oa} 対 既知 {so['value']}")
            if so and so.get("kind") == "inf" and st(a) == "optimal": bad.append(f"{p} {N} 種{s}: optimal 対 既知 実行不能")
            if so and so.get("kind") == "opt" and st(a) == "infeasible": bad.append(f"{p} {N} 種{s}: infeasible 対 既知 {so['value']}")
    print()
    # 問題ごと: 腕ごとの T・t*・証明の秒 (種 1・2)、閉じた理由
    print(f"### {th[1]}T 問題ごと (秒は種 1・2。「T / t* / 証明」、t* は最適解が出た時刻、「未」は解けていない)\n")
    print("| 問題 | " + " | ".join(ARMS) + " |")
    print("|---|" + "---|" * len(ARMS))
    for p in sorted({p for (p, c, s) in R if c.endswith(th)}):
        cells = []
        for arm in ARMS:
            xs = []
            for s in (1, 2):
                r = R.get((p, f"{arm}_{th}", s))
                if not r: xs.append("—"); continue
                to = topt(r)
                xs.append(f"{T(r):.0f}{'' if solved(r) else '未'}/{'-' if to is None else f'{to:.0f}'}/{'-' if to is None else f'{T(r) - to:.0f}'} {reason(r)}")
            cells.append("・".join(xs))
        print(f"| {p} | " + " | ".join(cells) + " |")
    print()
    # LCG の効き目の前後: t* を持つ回を腕ごとに足し合わせる (0 番のスレッド)
    print(f"### {th[1]}T 木の LCG の効き目 (最適解の前 / 後、t* を持ち診断の行がある回の和、0 番のスレッド)\n")
    print("| 腕 | 回 | LCG の秒 前 / 後 | LCG の節の矛盾 前 / 後 | 同 1 秒あたり 前 / 後 | 学んだ節で刈った / ノード (後) | LP の下界で刈った / ノード (後) | 実行不能で刈った / ノード (後) |")
    print("|---|---:|---|---|---|---|---|---|")
    for arm in ARMS:
        S = collections.defaultdict(float); n = 0
        for (p, c, s), r in R.items():
            if c != f"{arm}_{th}": continue
            to = topt(r)
            if to is None: continue
            a, b = split(r, to)
            if a is None: continue
            n += 1
            for k in KEYS: S["a_" + k] += a[k]; S["b_" + k] += b[k]
        if not n: continue
        sa = S["a_bank_secs"] + S["a_lcgt_secs"]; sb = S["b_bank_secs"] + S["b_lcgt_secs"]
        f = lambda x, y: f"{x / y:.3f}" if y else "-"
        print(f"| {arm} | {n} | {sa:.1f} / {sb:.1f} | {S['a_lcg_conf']:.0f} / {S['b_lcg_conf']:.0f} | {f(S['a_lcg_conf'], sa)} / {f(S['b_lcg_conf'], sb)} | "
              f"{S['b_lit_pruned']:.0f} / {S['b_nodes']:.0f} = {f(S['b_lit_pruned'], S['b_nodes'])} | {S['b_prune_bound']:.0f} / {S['b_nodes']:.0f} = {f(S['b_prune_bound'], S['b_nodes'])} | "
              f"{S['b_prune_infeas']:.0f} / {S['b_nodes']:.0f} = {f(S['b_prune_infeas'], S['b_nodes'])} |")
    print()
print(f"誤答・食い違い {len(bad)}: {bad[:30]}")
