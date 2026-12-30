"""README 9.1 節の表を作る: python3 readme9.py"""
import json, collections
g = lambda v: "—" if v is None else f"{v:.7g}"; A = {}; P = {r["problem"]: r["p0"] for r in map(json.loads, open("p0.jsonl"))}
for f in ("pilot.jsonl", "hard.jsonl"):
    for r in map(json.loads, open(f)):
        if r["arm"] == "row": A[r["problem"]] = r
B = {r["problem"]: r for r in map(json.loads, open("ser.jsonl"))}
CALL = "neos-4532248-waihi neos-5107597-kakapo glass4 neos-4338804-snowy supportcase42 map16715-04 rd-rplusc-21 fastxgemm-n2r6s0t2 neos-5195221-niemur dano3_5".split()
st = lambda r: "・".join(f"{k}{v}" for k in "PRCSL" if (v := collections.Counter(t["stage"] for t in r["tries"] if t["ok"])[k]))
print("| 問題 | 最適値 | 種 1: (a) → (b) (秒 T) | 種 1: (c) / 300 秒 | 種 2 (直列): (a) → (b) (秒 T) | 種 2: (c) / 300 秒 | 縮めた割合 | 当たった段 (種 2) | 既定の LCG | 判定 |\n|---|---|---|---|---|---|---|---|---|---|")
o = lambda r: g(r.get("c")) + " / " + g(r.get("c300")) + ("*" if r.get("c300_status") == "optimal" else "")
for n in sorted(B, key=lambda n: (not B[n].get("win"), n in CALL, n)):
    a, b = A[n], B[n]
    print("|", " | ".join([n, g(a["opt"]), f"{g(a['L'])} → {g(a['B'])} ({a['T']:.0f})", o(a), f"{g(b['L'])} → {g(b['B'])} ({b['T']:.0f})", o(b), f"{a['close']:.0%} / {b['close']:.0%}" if b.get("win") else "—", st(b) or "—", "**0 回**" if n in CALL else "回る", "**はっきり効く**" if b.get("win") and b["close"] >= .05 else "確かでない"]), "|")
