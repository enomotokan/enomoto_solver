"""絞った形 (ENOMOTO_MIP_DSE_LAZY=t) の P58 の比べ: python3 p58t_cmp.py [スレッド数]。違った組と、仕上げが起きた組だけを並べる。"""
import gzip, json, math, re, sys
from collections import Counter
from pathlib import Path
D = Path(__file__).resolve().parent; T = int(sys.argv[1]) if len(sys.argv) > 1 else 1
L = D.parent / "dynparam_20261223/logs"; p = {}
for l in open(D / "res_p58t.jsonl"):
    x = json.loads(l)
    if x["threads"] == T: p[(x["problem"], x["seed"], x["tag"].split("_")[1])] = x["result"]
c = Counter(); r = []
for q, s in sorted({k[:2] for k in p}):
    a, b = p.get((q, s, "off")), p.get((q, s, "on"))
    if not a or not b: continue
    f = L / f"dt{T}_on_{q}_s{s}{'' if T == 1 else f'_t{T}'}_ours.log.gz"
    m = re.findall(r"DSE_LAZY: solves (\d+)", gzip.open(f, "rt", errors="replace").read()) if f.exists() else []
    n = int(m[-1]) if m else -1
    so = a["status"] != "time_limit", b["status"] != "time_limit"
    same = (a["status"], a["nodes"], a["objective"]) == (b["status"], b["nodes"], b["objective"])
    c["組"] += 1; c[f"解けた off={so[0]} on={so[1]} 仕上げ={'あり' if n > 0 else 'なし' if n == 0 else '不明'} {'同じ' if same else '違う'}"] += 1
    if all(so): r.append((math.log((b["time"] + 1) / (a["time"] + 1)), n > 0))
    if n > 0 or so[0] != so[1] or (all(so) and a["objective"] is not None and abs(a["objective"] - b["objective"]) > 1e-4 * max(1, abs(a["objective"]))):
        print(q, s, "仕上げ", n, a["status"][:7], b["status"][:7], "解", a["objective"], b["objective"], "下界", a["bound"], b["bound"], "ノード", a["nodes"], b["nodes"], "秒", round(a["time"], 1), round(b["time"], 1))
for k, v in sorted(c.items()): print(v, k)
g = lambda v: math.exp(sum(v) / len(v)) if v else None
print("時間の比 on/off (+1 秒) 全部", g([x for x, _ in r]), "仕上げなし", g([x for x, n in r if not n]), "仕上げあり", g([x for x, n in r if n]))
