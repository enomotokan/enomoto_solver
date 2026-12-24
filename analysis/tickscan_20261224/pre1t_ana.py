"""前置きの FJ (PRE1T_FJ) の窓を「それまでに使った手間と同じだけ」に替えたときの机上の数え。
窓の換算: 解の出ない回の CPU 秒 S は今の窓 (手間 5 秒) に当たるとみて、窓 W 手間秒 = S x W / 5 秒。1 倍の窓を超えて解が出た回は失う。"""
import json, re
o = []
for f in ("scan_p58.jsonl", "scan_coll.jsonl"):
    for l in open(f):
        r = json.loads(l); tk = r["tk"] or {}
        for s in r["pre1t"][:1]:
            m = re.search(r"round ([\d.]+)s \(cap ([\d.]+)s\): (.*?) \(([\d.]+)s\)$", s)
            g = tk.get("pre1t_fj")
            if m and g: o.append((r["problem"], g[3], g[4], max(float(m[4]) - float(m[1]), 0.001), m[3].startswith("sol"), float(m[2])))
hit = [x for x in o if x[4]]; no = [x for x in o if not x[4]]
print("問題", len(o), "解あり", len(hit), "解なし", len(no))
print("解ありの手間 (秒) 大きい順", [(x[0], round(x[2], 2), "前", round(x[3], 2)) for x in sorted(hit, key=lambda x: -x[2])[:12]])
for name, w in (("今", lambda p: 5.0), ("前処理と同じ手間", lambda p: p), ("min(前処理, 5)", lambda p: min(p, 5.0)), ("上限 2.5", lambda p: 2.5), ("上限 1", lambda p: 1.0)):
    lost = [x[0] for x in hit if x[2] > w(x[3]) + 1e-9]
    sec = {x[0]: x[1] * min(w(x[3]), 6.0) / max(x[2], 1e-3) for x in no}
    print(f"{name}: 失う解 {len(lost)} {lost[:14]}; 解なしの秒の和 {sum(sec.values()):.1f}")
