"""enum_run.py の結果を P58・coll2017・benchmark240 に分けて数える。リポジトリの根から: python3 -I analysis/worse031_20261223/enum_count.py
列挙の秒 = 親とサブ MIP を含む P の各回の列挙の最大。cut (60 秒で打ち切り) で P の行が出ていないものは別に数える。"""
import json, os
D = "analysis/worse031_20261223/"
R = {}
for f in ("enum_coll.jsonl", "enum_coll2.jsonl"):
    if os.path.exists(D + f):
        for l in open(D + f): r = json.loads(l); R[r["p"]] = r
meta = json.load(open("analysis/coll2017_20261219/meta.json"))
SETS = {"P58": set(json.load(open("analysis/lcggain_20261208/p58.json"))),
        "coll2017": set(json.load(open("analysis/coll2017_20261219/problems.json"))["all"]),
        "benchmark240": {k for k, v in meta.items() if "benchmark" in v["tags"]}}
SETS["全部"] = set.union(*SETS.values())
en = lambda r: max((p[3] for p in r.get("passes") or []), default=0.0)
unk = lambda r: r.get("end") == "cut" and not r.get("passes")
for k, s in SETS.items():
    q = [R[p] for p in s if p in R]
    print(f"{k}: {len(s)} 問中 走り {len(q)}・失敗 {sum('err' in r for r in q)}・打ち切りで不明 {sum(map(unk, q))}・延長あり {sum(bool(r.get('ext')) for r in q)}・"
          + "・".join(f"{t}秒以上 {sum(en(r) >= t for r in q)}" for t in (1, 2, 5, 10)) + f"・うち延長あり 5 秒以上 {sum(en(r) >= 5 and bool(r.get('ext')) for r in q)}")
for r in sorted(R.values(), key=en, reverse=True):
    if en(r) >= 1.5: print("  ", r["p"], en(r), "延長" if r["ext"] else "-", r["end"], r["secs"], [k for k in list(SETS)[:3] if r["p"] in SETS[k]])
print("不明:", [(r["p"], bool(r["ext"]), r["enum_rows"], r["pts"][-1:] ) for r in R.values() if unk(r)])
print("失敗:", [r for r in R.values() if "err" in r][:5], "途中で終わった:", len([1 for r in R.values() if r.get("end") == "exit"]))
