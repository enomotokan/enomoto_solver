"""候補 W (symcap.md): symcap_scan.py の結果から、検出 (front・main・row) ごとに、上限の倍率で生成元の数・止めた理由が変わった問題を並べる。"""
import json, re, sys
from pathlib import Path
F = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / "res_symcap_scan.jsonl"
R = {(r["problem"], r["arm"]): r for r in map(json.loads, open(F))}
ARMS = ["half", "def", "dbl", "x10"]
def cell(d):
    """検出 1 回: 生成元 (探り + 深い探索)・止めた理由・探りが止まったか・手間"""
    dp = d.get("deep"); pr = d.get("probe")
    if dp is None: return (0, "-", False, 0, 0.0)
    return (dp["gens0"] + dp["gens"], dp["stop"], bool(pr and pr["stopped"]), dp["work"], dp["s"] + (pr["s"] if pr else 0))
def split(r):
    """front = 印の前の最後、main = SYMSIGN の印の次、row = phase row"""
    out = {}; seen = False
    for d in r["det"]:
        if d.get("phase") == "MAINMARK": seen = True
        elif d.get("phase") == "front": out["front"] = d
        elif d.get("phase") == "row": out["row"] = d
        elif seen and "refine" in d and "main" not in out: out["main"] = d
        elif d.get("phase") == "FINAL": out["final"] = d["text"].split("(")[0].split(",")[0].strip()
    return out
PR = sorted({p for p, _ in R}); S = {k: split(v) for k, v in R.items()}
print("問題数", len(PR), "前処理の中で終わった・行が出なかった:", sorted({(p, a) for (p, a), r in R.items() if r["end"] != "sym"}))
for ph in ("front", "main", "row"):
    n = sum("deep" in S[p, "def"].get(ph, {}) for p in PR); hit = ch = 0
    print(f"\n### {ph}: 探索に入った問題 {n}\n| 問題 | " + " | ".join(ARMS) + " |\n|---|" + "---|" * len(ARMS))
    for p in PR:
        c = {a: cell(S[p, a].get(ph, {})) for a in ARMS if (p, a) in S}
        if len(c) < 4: continue
        h = c["def"][1] not in ("end", "-") or c["def"][2]; v = len({x[0] for x in c.values()}) > 1
        hit += h; ch += v
        if h or v: print(f"| {p} | " + " | ".join(f"{x[0]} ({x[1]}{'・探り止' if x[2] else ''}, {x[4]:.2f} 秒)" for x in c.values()) + " |")
    print(f"既定で上限に当たった {hit} 問、倍率で生成元の数が変わった {ch} 問")
    for a in ARMS: print(f"  {a}: 探りと深い探索の秒の合計 {sum(cell(S[p, a].get(ph, {}))[4] for p in PR if (p, a) in S):.1f}")
print("\n主の最後の行 (生成元) が倍率で変わった問題:", [(p, [S[p, a].get("final") for a in ARMS]) for p in PR if all((p, a) in S for a in ARMS) and len({S[p, a].get("final") for a in ARMS}) > 1])
