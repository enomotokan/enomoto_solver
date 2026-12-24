"""値ごとの確かめの集計: python3 scr_ana.py → scr_pre.md。ノード数と値が既定と同じなら「同じ」、違えば 既定秒→外した秒 (ノード)。2 倍超に印 **。"""
import glob, json
from pathlib import Path
D = Path(__file__).resolve().parent
R = {}
for f in glob.glob(str(D / "res_scr_*.jsonl")):
    for l in open(f):
        r = json.loads(l); R[(r["tag"][4:], r["problem"])] = r["result"]
def t(x): return x.get("time") or 200
OK = ("optimal", "infeasible")
out = ["| 値 | 走 | 道筋が変わった | 2 倍超遅い | 2 倍超速い | 中身 (既定秒→外した秒、ノード数) |", "|---|--:|--:|--:|--:|---|"]
bad = []
for n in dict.fromkeys(k[0] for k in sorted(R)):
    if n == "def": continue
    ps = [p for (a, p) in R if a == n and ("def", p) in R]
    ch, slow, fast, c = 0, 0, 0, []
    for p in ps:
        d, g = R[("def", p)], R[(n, p)]
        if d["status"] == g["status"] == "optimal" and abs(d["objective"] - g["objective"]) > 1e-6 * max(1, abs(d["objective"])): bad.append((n, p, d["objective"], g["objective"]))
        if g["status"] not in OK + ("time_limit",): bad.append((n, p, g["status"]))
        same = d.get("nodes") == g.get("nodes") and d["status"] in OK and g["status"] in OK
        q = (t(g) + 1) / (t(d) + 1)
        if same and 0.67 < q < 1.5: continue
        ch += not same; slow += q > 2; fast += q < 0.5
        m = "**" if q > 2 else ""
        c.append(f"{m}{p} {t(d):.1f}→{t(g):.1f}{m} ({d.get('nodes')}→{g.get('nodes')})")
    out.append(f"| {n} | {len(ps)} | {ch} | {slow} | {fast} | {'、'.join(c)} |")
out.append(f"\n食い違い・異常: {bad or 'なし'}")
(D / "scr_pre.md").write_text("\n".join(out) + "\n"); print("\n".join(out))
