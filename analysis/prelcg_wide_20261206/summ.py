"""集計: python analysis/prelcg_wide_20261206/summ.py [res_s0.jsonl [腕の名前 ...]] → 標準出力 (腕ごとに既定 def と比べる。腕を省けば def 以外の全部)。
- 1T・4T ごとに、P (58 問) と見張り (pset2 の guard 19 問、P に含まれる) を分けて、腕 / def の解けた数・ずらし 10 秒の幾何平均比
  (問題ごとに種の平均の log の比、問題の間の平均と 95% 区間)。
- 1.3 倍超の差の問題 (問題ごとの比、または解けた / 解けないが分かれた回): 種ごとの秒と、腕の前処理の LCG (秒、なければ ticks)・閉じた段・
  受け渡しの回数 (PRECHAIN L summary の LCG への暫定解・LCG の解 → Local-MIP・打ち切り値つきの lpprobe)。
- 誤答: 既知の値 (analysis/candp2_20261203/solu.json) との不一致、同じ回の def と腕 の最適値の不一致・最適と実行不能の衝突。"""
import collections, json, math, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
R = {}
for l in open(sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] != "-" else D / "res_s0.jsonl"):
    if l.strip():
        r = json.loads(l); R[(r["problem"], r["cfg"], r["seed"])] = r
SOLU = json.loads((WT / "analysis" / "candp2_20261203" / "solu.json").read_text())
GU = {e["problem"] for e in json.loads((WT / "analysis" / "pset2_20261205" / "guard.json").read_text())["problems"]}
def st(r): return str(r["result"].get("status") or "").lower()
def solved(r): return st(r) in ("optimal", "infeasible") and (r["result"].get("time") or 1e9) <= r["tl"] + 1e-6
def t(r): return min(r["result"]["time"], r["tl"]) if solved(r) else r["tl"]
def same(a, b): return abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))


def lcg(r):
    """腕の回の前処理の LCG: (秒または ticks の文字列, 閉じた段, 受け渡しの文字列)"""
    g = r["result"].get("lcg") or {}
    ls = g.get("lines") or []
    secs = next((m.group(1) for l in ls for m in [re.search(r"PRELCG summary: secs ([0-9.]+)", l)] if m), None)
    amt = f"{float(secs):.1f}s" if secs else (f"{g.get('ticks', 0):.1e}t" if g.get("rounds") else "-")
    closed = next((re.search(r"round (\d+): (closed|the problem is infeasible)", l) for l in ls if re.search(r"round \d+: (closed|the problem is infeasible)", l)), None)
    cl = (f"{closed.group(1)}{'閉' if closed.group(2) == 'closed' else '不能'}" if closed else "-")
    sm = next((re.search(r"PRELCG summary: .*closed (optimal|infeasible)@round(\d+)", l) for l in ls if "PRELCG summary" in l), None)
    if sm: cl = f"{sm.group(2)}{'閉' if sm.group(1) == 'optimal' else '不能'}"
    if any("the presolve LCG continued in the root LP" in l for l in ls): cl += "根"
    m = next((re.search(r"incumbents to the LCG (\d+).*LCG solutions to Local-MIP (\d+), cutoff-based LCG bounds to FJ (\d+), LP probing with a cutoff (\d+)", l) for l in ls if "PRECHAIN L summary" in l), None)
    ho = "/".join(m.groups()) if m else "-"
    if any("presolve narrowed" in l for l in ls): ho += "再"
    return amt, cl, ho


bad = []
ARMS = sys.argv[2:] or sorted({c.rsplit("_", 1)[0] for (_, c, _) in R} - {"def"})
for arm, th in [(a, th) for a in ARMS for th in ("t1", "t4")]:
    N, B = f"{arm}_{th}", f"def_{th}"
    keys = sorted({(p, s) for (p, c, s) in R if (p, N, s) in R and (p, B, s) in R})
    if not keys: continue
    print(f"# {arm} 対 def、{th[1]}T: 組 {len(keys)}、状態 {dict(collections.Counter(st(R[(p, c, s)]) for p, s in keys for c in (N, B)))}\n")
    for p, s in keys:
        a, b = R[(p, N, s)], R[(p, B, s)]
        oa, ob = a["result"].get("objective"), b["result"].get("objective")
        if st(a) == st(b) == "optimal" and oa is not None and ob is not None and not same(oa, ob): bad.append(f"{p} {arm} {th} 種{s}: {oa} 対 def {ob}")
        if {st(a), st(b)} == {"optimal", "infeasible"}: bad.append(f"{p} {arm} {th} 種{s}: {st(a)} 対 def {st(b)}")
        so = SOLU.get(p)
        for x in (a, b):
            ox = x["result"].get("objective")
            if so and so.get("kind") == "opt" and st(x) == "optimal" and ox is not None and not same(ox, so["value"]): bad.append(f"{p} {x['cfg']} 種{s}: {ox} 対 既知 {so['value']}")
            if so and so.get("kind") == "inf" and st(x) == "optimal": bad.append(f"{p} {x['cfg']} 種{s}: optimal 対 既知 実行不能")
    for lab, sel in (("P (58 問)", lambda p: True), ("見張り (pset2 の guard 19 問)", lambda p: p in GU)):
        ks = [(p, s) for p, s in keys if sel(p)]
        byp = collections.defaultdict(list)
        for p, s in ks: byp[p].append(s)
        logs = {p: sum(math.log((t(R[(p, N, s)]) + 10) / (t(R[(p, B, s)]) + 10)) for s in ss) / len(ss) for p, ss in byp.items()}
        v = list(logs.values()); n = len(v)
        if n == 0: continue
        m = sum(v) / n
        h = 1.96 * ((sum((x - m) ** 2 for x in v) / (n - 1)) ** 0.5) / n ** 0.5 if n > 1 else float("nan")
        na = sum(solved(R[(p, N, s)]) for p, s in ks); nb = sum(solved(R[(p, B, s)]) for p, s in ks)
        print(f"## {arm} {th[1]}T {lab}: 回 {len(ks)} ({n} 問)、解けた def {nb} → {arm} {na}、ずらし 10 秒の幾何平均比 ({arm} / def) {math.exp(m):.3f} [{math.exp(m - h):.3f}, {math.exp(m + h):.3f}]\n")
        if lab.startswith("見張り"): continue
        big = [p for p in byp if abs(logs[p]) > math.log(1.3) or any(solved(R[(p, N, s)]) != solved(R[(p, B, s)]) for s in byp[p])]
        if big:
            print(f"| 問題 | 比 | def 秒 (種ごと) | {arm} 秒 | {arm} の前処理の LCG (秒か ticks) | 閉じた段 | 受け渡し (LCG へ暫定解 / LCG 解→LM / 範囲→FJ / lpprobe) |")
            print("|---|---:|---|---|---|---|---|")
            for p in sorted(big, key=lambda q: -logs[q]):
                fs = lambda c: "・".join(f"{t(R[(p, c, s)]):.1f}" + ("" if solved(R[(p, c, s)]) else "未") for s in byp[p])
                L = [lcg(R[(p, N, s)]) for s in byp[p]]
                print(f"| {p}{' (見張り)' if p in GU else ''} | {math.exp(logs[p]):.2f} | {fs(B)} | {fs(N)} | {'・'.join(x[0] for x in L)} | {'・'.join(x[1] for x in L)} | {'・'.join(x[2] for x in L)} |")
            print()
print(f"誤答・食い違い {len(bad)}: {bad[:20]}")
