"""検出の集計: python3 det.py [置き場 (既定 det)]"""
import json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; P = json.loads((D / "problems.json").read_text()); O = D / (sys.argv[1] if len(sys.argv) > 1 else "det")
R = {}
for n in P["all"]:
    f = O / f"{n}.txt"
    if not f.exists(): R[n] = None; continue
    m = re.search(r"RLT: detect n (\d+) m (\d+).*? time ([\d.]+).*?products (\d+) \(eq (\d+), both (\d+), under (\d+), over (\d+); int\*int (\d+)\) relations (\d+) \[(.*?)\].*?clique_exact (\d+).*?rows3 (\d+)", f.read_text())
    R[n] = m and dict(n=int(m[1]), t=float(m[3]), prod=int(m[4]), eq=int(m[5]), both=int(m[6]), under=int(m[7]), over=int(m[8]), rel=int(m[10]), src={a: int(b) for a, b in re.findall(r"(\S+) (\d+)", m[11])}, clq=int(m[12]), r3=int(m[13]))
def line(name, L):
    d = [R[n] for n in L if R[n]]; h = [r for r in d if r["prod"]]
    print(f"{name}: 問題 {len(L)}、検出まで着いた {len(d)}、積あり {len(h)} (等式あり {sum(r['eq']>0 for r in h)}、両側 {sum(r['both']+r['eq']>0 for r in h)}、100 個以上 {sum(r['prod']>=100 for r in h)})、クリークだけ {sum(r['prod']==0 and r['clq']>0 for r in d)}、最長 {max((r['t'] for r in d), default=0):.2f} 秒")
    for s in ("rel+rel", "rel+ib", "rel+clq", "rel+row2", "rel+bnd", "ib+row2"): print(f"   {s}: {sum(r['src'][s]>0 for r in h)} 問、{sum(r['src'][s] for r in h)} 本")
line("18 問", P["hard"]); line("P58", P["p58"]); line("256 問", P["all"])
print("着かなかった:", [n for n in P["all"] if R[n] is None])
if "-v" in sys.argv or True:
    print("| 問題 | 積 | 等式 | 両側 | 下 | 上 | 関係 | 出どころ | 秒 |\n|---|---|---|---|---|---|---|---|---|")
    for n in P["all"]:
        r = R[n]
        if r and r["prod"]: print(f"| {'**' * (n in P['hard'])}{n}{'**' * (n in P['hard'])} | {r['prod']} | {r['eq']} | {r['both']} | {r['under']} | {r['over']} | {r['rel']} | {'、'.join(f'{a} {b}' for a, b in r['src'].items() if b)} | {r['t']:.2f} |")
