"""res.jsonl と logs/ から表を作る: python analysis/scceq_20261207/summarize.py
- 列: 状態・秒 (既定 / SCC、A / A+SCC)、木の前の最後の前処理の後の自由な列の数 (クリーク拡張か根の LP の行の前の最後の
  「free columns X -> Y」の Y)、SCCEQ の同値・固定・捨てた組、プロービングが見つけていない同値、PRELCG の回の同値。"""
import gzip, json, re
from pathlib import Path
D = Path(__file__).resolve().parent
rs = [json.loads(l) for l in open(D / "res.jsonl") if l.strip()]


def cols(r):
    f = D / "logs" / f"{r['problem']}_{r['cfg']}_t{r['threads']}_s{r['seed']}_{r['src']}.log.gz"
    if not f.exists(): return None
    err = gzip.open(f, "rt").read()
    cut = min([i for i in (err.find("MIP: clique extension"), err.find("MIP: root LP size")) if i >= 0] or [len(err)])
    c = re.findall(r"free columns \d+ -> (\d+)", err[:cut])
    return int(c[-1]) if c else None


def scc(r):
    t = r["result"].get("scc_total") or ""
    m = re.search(r"equivalences (\d+), fixings (\d+), transitive pairs removed (\d+)", t)
    return tuple(map(int, m.groups())) if m else (0, 0, 0)


by = {(r["problem"], r["threads"], r["seed"], r["cfg"]): r for r in rs}
print("| 問題 | T | 種 | 既定 | SCC | A | A+SCC | 列 (既定/SCC/A/A+SCC) | SCC: 同値・固定・捨てた組 (新しい同値) | A+SCC: 同値・固定・捨てた組 (新しい同値, PRELCG の回) |")
print("|---|---|---|---|---|---|---|---|---|---|")
probs = list(dict.fromkeys(r["problem"] for r in rs))
sums = {c: [0.0, 0] for c in ("def", "scc", "A", "Ascc")}
for th in ("1", "4"):
    for sd in (1, 2):
        for p in probs:
            row = [by.get((p, th, sd, c)) for c in ("def", "scc", "A", "Ascc")]
            if any(x is None for x in row): continue
            def st(x):
                s = x["result"].get("status"); t = x["result"].get("time") or 0
                return f"{t:.1f}" if s in ("optimal", "infeasible") else f"{s} {t:.0f}"
            for c, x in zip(("def", "scc", "A", "Ascc"), row):
                sums[c][0] += min(x["result"].get("time") or 300, 300); sums[c][1] += x["result"].get("status") in ("optimal", "infeasible")
            e1, f1, r1 = scc(row[1]); e3, f3, r3 = scc(row[3])
            print(f"| {p} | {th} | {sd} | {st(row[0])} | {st(row[1])} | {st(row[2])} | {st(row[3])} | {'/'.join(str(cols(x)) for x in row)} | "
                  f"{e1}・{f1}・{r1} ({row[1]['result']['scc_fresh_probe']}) | {e3}・{f3}・{r3} ({row[3]['result']['scc_fresh_probe']}, {row[3]['result']['scc_prelcg_equiv']}) |")
print()
for c, (t, n) in sums.items(): print(f"- {c}: 解けた数 {n}、秒の和 {t:.1f}")
# 目的値の一致 (postsolve の確かめ)
bad = []
for p in probs:
    objs = {round(r["result"]["objective"], 4) for r in rs if r["problem"] == p and r["result"].get("status") == "optimal"}
    if len(objs) > 1: bad.append((p, objs))
print("目的値の食い違い:", bad or "なし")
syms = {}
for r in rs: syms.setdefault((r["problem"], r["cfg"]), set()).add(re.sub(r"\(.*", "", (r["result"].get("sym") or "")[15:]).strip())
print("対称性の行の違い (既定と SCC):", [(p) for p in probs if syms.get((p, "def")) != syms.get((p, "scc"))])
print("対称性の行の違い (A と A+SCC):", [(p) for p in probs if syms.get((p, "A")) != syms.get((p, "Ascc"))])
