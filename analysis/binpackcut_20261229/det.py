"""検出の集計: python3 det.py [置き場 (既定 det)]"""
import json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; P = json.loads((D / "problems.json").read_text()); O = D / (sys.argv[1] if len(sys.argv) > 1 else "det")
F = "pack partrows items used bins y1 ymany strict relaxed exact avgcols avgitems maxweights card loose one".split(); R = {}
for n in dict.fromkeys(P["named"] + P["all"]):
    f = O / f"{n}.txt"; t = f.read_text() if f.exists() else ""
    R[n] = [{k: float(re.search(rf" {k} ([\d.]+)", m[0])[1]) for k in F} for m in re.finditer(r"PACKCUT: detect.*", t)][:2] or None
hit = lambda n, i: bool(R[n]) and len(R[n]) > i and R[n][i]["pack"] == 1
for name, k in (("名指しの 12 問", "named"), ("P58", "p58"), ("256 問", "all")):
    L = P[k]; print(f"{name}: 検出まで着いた {sum(bool(R[n]) for n in L)}/{len(L)}、箱詰め型 {sum(hit(n, 0) for n in L)} (緩めない箱の行が 2 本以上 {sum(hit(n, 0) and R[n][0]['strict'] >= 2 for n in L)}、開閉の列あり {sum(hit(n, 0) and R[n][0]['y1'] + R[n][0]['ymany'] > 0 for n in L)})、最適値で量を抑えると {sum(hit(n, 1) for n in L)}")
print("着かなかった:", [n for n in P["all"] if not R[n]])
print("| 問題 | 品物の行 (使った / 箱に入る) | 箱の行 | 開閉 1 本 / 段あり | 緩めない | 箱あたりの列 / 品物 | 重みの種類 | 基数・効かない・1 品だけの行 | 最適値で抑えたときの箱の行 |\n|---|---|---|---|---|---|---|---|---|")
for n in R:
    if not R[n] or not (hit(n, 0) or hit(n, 1) or n in P["named"]): continue
    a = R[n][0]; g = lambda k: f"{a[k]:g}"; b = "**" * (n in P["named"])
    print(f"| {b}{n}{b} | {g('partrows')} ({g('items')} / {g('used')}) | {g('bins')}{'' if hit(n, 0) else ' (型でない)'} | {g('y1')} / {g('ymany')} | {g('strict')} | {g('avgcols')} / {g('avgitems')} | {g('maxweights')} | {g('card')}・{g('loose')}・{g('one')} | {R[n][1]['bins']:g} |")
