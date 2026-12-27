"""目的が連続の 1 列の候補で k・3 が働くかを k3 のログから数える (HEAD5 の依頼 2、2026-12-27、02f7a4146e・1T)。
候補は MPS で目的の係数が非整数の 1 列だけの問題と、WIDECOEF の一覧 (前処理の後で 1 列) を合わせたもの。
ソルバーが 1 列と見たかは「OBJUB: column … is the objective」の行で決める。
k = 「presolving again with the bound on the objective」、3 = Local-MIP で解が良くなった (結果が no でない)。
使い方: python3 kh_count_GGo5.py [札 kh3_1T kf k3 の分は kfk3_1T・kgk3_1T も読む]"""
import gzip, json, re
from pathlib import Path
D = Path(__file__).resolve().parent; L = D.parent / "removeC_20261224" / "logs"
rows = []
def better(l):
    """3 の Local-MIP が解を良くしたか (最小化の向き、もとの解なし nothing からの発見を含む)"""
    if not l or l[1] == "no": return False
    return l[0] == "nothing" or float(l[1]) < float(l[0]) - 1e-9 * max(1.0, abs(float(l[0])))
for res, tag in [("res_kh_GGo5.jsonl", "kh3_1T"), ("res_kf_GGo5.jsonl", "kfk3_1T"), ("res_kg_GGo5.jsonl", "kgk3_1T")]:
    for r in map(json.loads, open(D / res)):
        if r["tag"] != tag: continue
        f = L / f"{tag}_{r['problem']}_s1.log.gz"
        x = gzip.open(f, "rt").read() if f.exists() else ""
        col = bool(re.search(r"OBJUB: column \d+ .* is the objective", x))
        k = x.count("presolving again with the bound on the objective")
        l3 = re.findall(r"OBJUB 3: Local-MIP in the presolved problem from (\S+): (\S+)", x)
        s = r["result"]
        rows.append((r["problem"], tag, col, k, l3[0] if l3 else None, s["status"], s.get("time"), s.get("objective")))
print("| 問題 | 札 | 1 列と見た | k | 3 の Local-MIP | 結果 |"); print("|---|---|---|---|---|---|")
for p, t, c, k, l, st, tm, ob in rows:
    print(f"| {p} | {t} | {'はい' if c else 'いいえ'} | {k} | {'-' if not l else (l[0] + '→' + l[1] + (' 良' if better(l) else ''))} | {st} {tm:.1f}s {ob} |")
base = {}
for p, t, c, k, l, *_ in rows:
    b = p.split("__")[0]; e = base.setdefault(b, [False, False, False]); e[0] |= c; e[1] |= k > 0; e[2] |= better(l)
for c in (True, False):
    B = {b: e for b, e in base.items() if e[0] == c}
    print(f"\n1 列と見た={c}: {len(B)} 問、k {sum(e[1] for e in B.values())}、3 {sum(e[2] for e in B.values())}、どちらか {sum(e[1] or e[2] for e in B.values())}: {[b for b, e in B.items() if e[1] or e[2]]}")
print(f"\n問題数 {len(base)}、1 列と見た {sum(e[0] for e in base.values())}、k が働いた {sum(e[1] for e in base.values())}、"
      f"3 が働いた {sum(e[2] for e in base.values())}、どちらか {sum(e[1] or e[2] for e in base.values())}")
print("k:", [b for b, e in base.items() if e[1]]); print("3:", [b for b, e in base.items() if e[2]])
