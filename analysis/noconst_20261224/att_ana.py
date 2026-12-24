"""値を絞る走の集計: python3 att_ana.py → att.md。束で道筋が変わった (問題, 種) で、値 1 つ (q3・q4 は変化を見ていない値の組) だけを
なくしたとき、既定 (同じ並列の走) とノード数・LP の根の値・状態が違うかを見る。既定どうし (P58 の直列の走と今回) が違うものは「揺れ」。"""
import collections, glob, json
from pathlib import Path
D = Path(__file__).resolve().parent; R = {}; P = {}
for f in glob.glob(str(D / "res_att_*.jsonl")):
    for l in open(f): r = json.loads(l); R[(r["problem"], r["seed"], r["tag"][4:])] = r["result"]
for s in (3, 4):
    for l in open(D / f"res_p58_s{s}.jsonl"): r = json.loads(l); P[(r["problem"], s, r["tag"][4:])] = r["result"]
key = lambda r: (r["status"], r.get("nodes"), r.get("root_bound"))
fmt = lambda r: f"{r.get('time') or 0:.0f}秒/{r.get('nodes')}"
noisy = {(p, s) for (p, s, a) in R if a == "def" and key(R[p, s, a]) != key(P[p, s, a])}
out = [f"既定どうしが違う (揺れ): {', '.join(f'{p} s{s}' for p, s in sorted(noisy)) or 'なし'}", "", "| 値 | 走 | 道筋が変わった | 秒の比 (変わった組、+10 の相乗平均) | 変わった組 (既定 → 値、秒/ノード) |", "|---|--:|--:|--:|---|"]
import math
for a in sorted({k[2] for k in R} - {"def"}):
    n = 0; c = []; rt = []
    for (p, s, x), r in sorted(R.items()):
        if x != a: continue
        n += 1; d = R[p, s, "def"]
        if key(d) != key(r):
            t = lambda q: min(q.get("time") or 300, 300) if q["status"] in ("optimal", "infeasible") else 300
            rt.append(math.log((t(r) + 10) / (t(d) + 10))); c.append(f"{p}{'(揺)' if (p, s) in noisy else ''} s{s} {fmt(d)}→{fmt(r)}")
    out.append(f"| {a} | {n} | {len(c)} | {math.exp(sum(rt) / len(rt)) if rt else 1:.3f} | {'; '.join(c)} |")
bad = [f"{p} s{s} {a} {r['status']} {r.get('objective')}" for (p, s, a), r in R.items() if r["status"] not in ("optimal", "infeasible", "time_limit") or (r["status"] == "optimal" == P[p, s, "def"]["status"] and abs(r["objective"] - P[p, s, "def"]["objective"]) > 1e-6 * max(1, abs(r["objective"])))]
out += ["", f"誤答・異常: {bad or 'なし'}"]
(D / "att.md").write_text("\n".join(out) + "\n"); print("\n".join(out))
