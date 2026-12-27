"""ns2071214・nerang の並び替え q3〜q5 × 既定 / k / k3 (1T・300 秒、02f7a4146e) の表 (HEAD5 の依頼、2026-12-27)。
res_kg_GGo5.jsonl を読み、セルは 秒 または 時間切れの 解/下界。k・k3 のログから k が働いた回数・3 の Local-MIP の結果を出す。"""
import gzip, json, re
from pathlib import Path
D = Path(__file__).resolve().parent; L = D.parent / "removeC_20261224" / "logs"
R = {(r["tag"], r["problem"]): r for r in map(json.loads, open(D / "res_kg_GGo5.jsonl"))}
def cell(r):
    s = r["result"]
    return f"{s['time']:.1f}" if s["status"] == "optimal" else f"TL {s.get('objective')!s:.8}/{s.get('bound')!s:.8}"
def work(t, q):
    f = L / f"kg{t}_1T_{q}_s1.log.gz"
    if not f.exists(): return "-"
    x = gzip.open(f, "rt").read()
    k = x.count("presolving again with the bound on the objective")
    l3 = re.findall(r"OBJUB 3: Local-MIP in the presolved problem from (\S+): (\S+)", x)
    return f"k {k}" + (f"・3 {l3[0][0]}→{l3[0][1]}" if l3 else "")
print("| 問題 | 既定 | k | k3 | k の働き | k3 の働き |"); print("|---|---|---|---|---|---|")
for p in ["ns2071214", "neos-5193246-nerang"]:
    for v in ["__q3", "__q4", "__q5"]:
        q = p + v
        print(f"| {q} | " + " | ".join(cell(R[(f'kg{t}_1T', q)]) for t in ["def", "k", "k3"]) + f" | {work('k', q)} | {work('k3', q)} |")
