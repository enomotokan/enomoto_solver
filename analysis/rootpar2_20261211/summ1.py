"""ROOTPAR2 の段 1 の集計 (既定 def と w の比べ、4T): python analysis/rootpar2_20261211/summ1.py [結果...] → Markdown を標準出力へ
- 組 = 同じ (問題, 組, 種) の def と w。両腕そろった組だけ比べる。答えの食い違い・crash も見る。
- 時間: シフト幾何平均 (時間切れは上限、shift 10) と、比 w/def の組ごとの幾何平均 (秒 + 1)。
- 根の段 (前処理 + 根、PARSCALE と同じく TREEPAR の木の始まりと前処理の秒から) の秒と、全体に占める割合。
- w が持ち越したサブ MIP の本数 (MIP: ROOTPAR2 w の行は残していないので、根の段の秒の差で見る)。"""
import glob, json, math, re, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
files = sys.argv[1:] or sorted(glob.glob(str(D / "res1_*.jsonl")))
R = {}
for f in files:
    for l in open(f, encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            R[(r["problem"], r["set"], r["cfg"], r["seed"])] = r


def solved(r):
    return r["result"]["status"] in ("optimal", "infeasible")


def tt(r):
    return min(r["result"].get("time") or r["tl"], r["tl"]) if solved(r) else r["tl"]


def root(r):
    """根の段の秒 (前処理 + 求解の始めから木に入るまで)。木に入らなければ全体"""
    L = r["result"].get("lcg", {}).get("lines", [])
    t = [l for l in L if l.startswith("TREEPAR: total")]
    T = r["result"].get("time") or 0.0
    if not t:
        return T
    m = re.search(r"total ([0-9.]+)s tree start ([0-9.]+)s", t[-1])
    return min(T, max(0.0, T - float(m[1])) + float(m[2]))


def sgm(v, sh=10.0):
    return math.exp(sum(math.log(x + sh) for x in v) / len(v)) - sh if v else float("nan")


def gm(v):
    return math.exp(sum(math.log(x) for x in v) / len(v)) if v else float("nan")


pairs = []
for (p, s, cfg, seed), a in R.items():
    if cfg != "def_t4":
        continue
    b = R.get((p, s, "w_t4", seed))
    if b:
        pairs.append((p, s, seed, a, b))
print("# ROOTPAR2 段 1: 4T の既定 (def) と w の比べ\n")
print(f"- 結果: {', '.join(Path(f).name for f in files)}。回 {len(R)}、組 {len(pairs)}")
print(f"- 版: {dict((c, sum(1 for r in R.values() if r.get('commit') == c)) for c in {r.get('commit') for r in R.values()})}、"
      f"台: {dict((c, sum(1 for r in R.values() if r.get('cpu') == c)) for c in {r.get('cpu') for r in R.values()})}")
crash = [k for k, r in R.items() if r["result"]["status"] not in ("optimal", "infeasible", "time_limit")]
bad = []
for p, s, seed, a, b in pairs:
    x, y = a["result"], b["result"]
    if x["status"] == y["status"] == "optimal" and abs(x["objective"] - y["objective"]) > 1e-6 * max(1, abs(x["objective"])):
        bad.append((p, seed, x["objective"], y["objective"]))
    if {x["status"], y["status"]} == {"optimal", "infeasible"}:
        bad.append((p, seed, x["status"], y["status"]))
print(f"- crash・killed: {len(crash)} {crash[:5]}、答えの食い違い: {len(bad)} {bad[:5]}\n")
print("| 群 | 組 | 解けた (def / w) | 時間 SGM (def / w) | 比 w/def (秒+1 の幾何平均) | 根の段の秒 (def / w の幾何平均) | 根の割合 (def / w) | 片方だけ解けた (def / w) |")
print("|---|---|---|---|---|---|---|---|")


def row(lab, ps):
    if not ps:
        return
    sd = sum(solved(a) for *_, a, b in ps); sw = sum(solved(b) for *_, a, b in ps)
    td = sgm([tt(a) for *_, a, b in ps]); tw = sgm([tt(b) for *_, a, b in ps])
    ra = gm([(tt(b) + 1) / (tt(a) + 1) for *_, a, b in ps])
    rd = gm([root(a) + 0.01 for *_, a, b in ps]); rw = gm([root(b) + 0.01 for *_, a, b in ps])
    fd = gm([max(root(a), 0.01) / max(tt(a), 0.01) for *_, a, b in ps]); fw = gm([max(root(b), 0.01) / max(tt(b), 0.01) for *_, a, b in ps])
    od = sum(1 for *_, a, b in ps if solved(a) and not solved(b)); ow = sum(1 for *_, a, b in ps if solved(b) and not solved(a))
    print(f"| {lab} | {len(ps)} | {sd} / {sw} | {td:.1f} / {tw:.1f} | {ra:.3f} | {rd:.2f} / {rw:.2f} | {fd:.3f} / {fw:.3f} | {od} / {ow} |")


row("全部", pairs)
row("P58 60 秒", [x for x in pairs if x[1] == "p58"])
row("lcgproof 300 秒", [x for x in pairs if x[1] == "lcgproof"])
row("def の根の段が 5 秒以上", [x for x in pairs if root(x[3]) >= 5])
row("def で 10 秒以上か解けない", [x for x in pairs if tt(x[3]) >= 10])
print()
print("## 根の段が 1 秒以上変わった組 (根の段の差の大きい順)\n")
print("| 問題 | 組 | 種 | def (根 / 全体 / 状態) | w (根 / 全体 / 状態) |")
print("|---|---|---|---|---|")
for p, s, seed, a, b in sorted(pairs, key=lambda x: root(x[4]) - root(x[3])):
    if abs(root(b) - root(a)) >= 1:
        print(f"| {p} | {s} | {seed} | {root(a):.1f} / {tt(a):.1f} / {a['result']['status']} | {root(b):.1f} / {tt(b):.1f} / {b['result']['status']} |")
