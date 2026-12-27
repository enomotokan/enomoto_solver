"""OBJUB 見積もりの漏れを直した 3 本目の版 (02f7a4146e) の既定・k3 の表 (HEAD5 の依頼、2026-12-27)。res_kf_GGo5.jsonl を読み、問題 × 並び (×1・q1・q2) ごとに
秒 (時間切れは解/下界) と、k3 のログで k が働いた回数 (前処理のかけ直し)・3 の Local-MIP で解が良くなった回数・再スタートで解の値を使った回数 / 見送った回数を出す。
比は (秒+1) の幾何平均 (時間切れは 300 秒)。使い方: python3 kf_tab_GGo5.py [res] [札の頭 kf]"""
import gzip, json, math, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; L = D.parent / "removeC_20261224" / "logs"
R = [json.loads(l) for l in open(sys.argv[1] if len(sys.argv) > 1 else D / "res_kf_GGo5.jsonl")]; H = sys.argv[2] if len(sys.argv) > 2 else "kf"
by = {(r["tag"], r["problem"]): r for r in R}
P = list(dict.fromkeys(r["problem"].split("__")[0] for r in R))
def cell(r):
    s = r["result"]
    return f"{s['time']:.1f}" if s["status"] == "optimal" else f"TL {s.get('objective')!s:.8}/{s.get('bound')!s:.8}" if s["status"] == "time_limit" else s["status"]
sec = lambda r: r["result"]["time"] if r["result"]["status"] == "optimal" else 300.0
def cnt(q):
    f = L / f"{H}k3_1T_{q}_s1.log.gz"
    if not f.exists(): return "-"
    t = gzip.open(f, "rt").read()
    k = t.count("presolving again with the bound on the objective")
    l3 = len([m for m in re.findall(r"OBJUB 3: Local-MIP in the presolved problem from \S+: (\S+)", t) if m != "no"])
    ru = len(re.findall(r"OBJUB: restart: the solution value .*; used", t)); rn = len(re.findall(r"OBJUB: restart: the solution value .*; not used", t))
    return f"k {k}・3 {l3}・再 {ru}/{rn}"
print("| 問題 | 既定 | k3 | k3 の働き (k・3 の Local-MIP の改善・再スタートで使った/見送った) |"); print("|---|---|---|---|")
lr, lw = [], []
for v in ["", "__q1", "__q2"]:
    for p in P:
        q = p + v; a, b = by.get((f"{H}def_1T", q)), by.get((f"{H}k3_1T", q))
        if not a and not b: continue
        w = cnt(q); print(f"| {q} | {cell(a) if a else '-'} | {cell(b) if b else '-'} | {w} |")
        if a and b:
            x = math.log((sec(b) + 1) / (sec(a) + 1)); lr.append(x)
            if w != "-" and w != "k 0・3 0・再 0/" + w.split("/")[-1]: lw.append(x)
print(f"\nk3 / 既定: {math.exp(sum(lr) / len(lr)):.3f} ({len(lr)} 組)")
