#!/usr/bin/env python3
"""段 b の集計: def と t (ROWKEEP=1、形 t) を問題 × 種で並べる。

- def は段 a (res_a0/1/2 の def_t1、版 90d73c851) と段 b (res_b0/1・res_pg の def_t1、版 11c0535c0)、t は段 b の rkt_t1。
- 台: res_a0 は FcsJ段a (基準)、res_b0・res_pg は FcsJ (同じ台でも段 b の後の回し直しで pk1 が 101.6 → 74.1 秒と速く、時刻で速さが変わるので別に扱う。
  段 b の間の速さが回し直しのときと同じとみなす)、res_a1 は FVbj、res_a2・res_b1 は J2UA。
- 秒の補正: 基準は段 a の FcsJ (res_a0、種 1)。各台の速さの係数 f = 基準の def の秒 / その台の def の回し直しの秒
  (set "speed" の行、misc07・pk1・neos5 の種 1) の幾何平均。補正後の秒 = 秒 × f。回し直しのない台は f = 1 とし、印 * を付ける。
- 打ち切りの問題は上下界を並べる。解けた問題は秒の比 ((t + 10) / (def + 10)、補正後。1 秒に満たない問題で比が振れないよう 10 秒ずらす) とノードの比を出す。
使い方: python3 analysis/rowkeep_20261222/sum_b.py [speed の res ...]
"""
import json, math, sys, collections
from pathlib import Path

D = Path(__file__).resolve().parent
SRC = {"a0": "FcsJ段a", "a1": "FVbj", "a2": "J2UA", "b0": "FcsJ", "b1": "J2UA", "pg": "FcsJ"}
SPEED_FILES = {"FcsJ": [D / "res_pg.jsonl"], "J2UA": [D / f for f in sys.argv[1:]] or [D / "res_speed_J2UA.jsonl"]}

rows = []
for tag, m in SRC.items():
    f = D / f"res_{tag}.jsonl"
    if not f.exists():
        continue
    for l in open(f):
        r = json.loads(l)
        r["_m"] = m; r["_tag"] = tag
        rows.append(r)

# 速さの係数
ref = {r["problem"]: r["result"]["time"] for r in rows if r["_tag"] == "a0" and r["cfg"] == "def_t1" and r["seed"] == 1}
fac = {}
for m, fs in SPEED_FILES.items():
    lr = []
    for f in fs:
        if not f.exists():
            continue
        for l in open(f):
            r = json.loads(l)
            if r.get("set") == "speed" and r["result"].get("status") == "optimal" and r["problem"] in ref:
                lr.append(math.log(ref[r["problem"]] / r["result"]["time"]))
                print(f"速さ {m} {r['problem']}: 基準 {ref[r['problem']]:.1f} 秒 / 回し直し {r['result']['time']:.1f} 秒 (ノード {r['result']['nodes']})")
    if lr:
        fac[m] = math.exp(sum(lr) / len(lr))
for m in ("FcsJ段a", "FcsJ", "FVbj", "J2UA"):
    print(f"係数 {m}: {fac.get(m, 1.0):.3f}{'' if m in fac else (' (基準)' if m == 'FcsJ段a' else ' (回し直しなし、1 とする)')}")

def get(cfg_set):
    out = {}
    for r in rows:
        if r.get("set") == "speed":
            continue
        if r["cfg"] in cfg_set:
            out[(r["problem"], r["seed"])] = r
    return out

dd = get({"def_t1"}); tt = get({"rkt_t1"})
keys = sorted(set(dd) & set(tt))
print()
print("| 問題 | 種 | def 台 | t 台 | def 秒 (補正) | t 秒 (補正) | 秒の比 | def ノード | t ノード | ノードの比 | 打ち切りの下界 def / t | 上界 def / t |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|")
solved = collections.Counter(); lt = []; ln = []; per = collections.defaultdict(list)
for k in keys:
    a, b = dd[k], tt[k]
    ra, rb = a["result"], b["result"]
    fa, fb = fac.get(a["_m"], 1.0), fac.get(b["_m"], 1.0)
    sa, sb = ra["status"] == "optimal", rb["status"] == "optimal"
    solved["def"] += sa; solved["t"] += sb
    ta, tb = ra["time"] * fa, rb["time"] * fb
    mk = lambda m: m + ("" if m in fac else "*")
    ratio = nr = ""
    if sa and sb:
        x = (tb + 10) / (ta + 10); ratio = f"{x:.2f}"; lt.append(math.log(x)); per[k[0]].append(math.log(x))
        y = rb["nodes"] / max(1, ra["nodes"]); nr = f"{y:.2f}"; ln.append(math.log(max(y, 1e-9)))
    lb = ub = ""
    if not (sa and sb):
        lb = f"{ra.get('bound'):.6g} / {rb.get('bound'):.6g}"
        ub = f"{ra.get('objective')} / {rb.get('objective')}"
    print(f"| {k[0]} | {k[1]} | {mk(a['_m'])} | {mk(b['_m'])} | {ra['time']:.1f} ({ta:.1f}) | {rb['time']:.1f} ({tb:.1f}) | {ratio} | {ra['nodes']} | {rb['nodes']} | {nr} | {lb} | {ub} |")
print()
print(f"組 {len(keys)}、解けた数 def {solved['def']} / t {solved['t']}")
if lt:
    print(f"両方解けた {len(lt)} 組: 秒の比の幾何平均 {math.exp(sum(lt)/len(lt)):.3f}、ノードの比の幾何平均 {math.exp(sum(ln)/len(ln)):.3f}")
    for p, v in sorted(per.items()):
        print(f"  {p}: 秒の比 {math.exp(sum(v)/len(v)):.3f} ({len(v)} 種)")
missing = sorted(set(tt) - set(dd))
if missing:
    print("def のない t:", missing)
