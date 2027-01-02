"""必ずやり直す実験の表: python3 ftab.py → ftab.md。閉じ % は A と同じ物差し。隙間 = (解 − 下界)/|解|。"""
import json
from common import *; from shape import pct
R = {}
for r in map(json.loads, open(D / "force.jsonl")): R[r["problem"], r["th"], r["seed"], r["arm"]] = r
O = ["| 問題 | T | 種 | 既定: 閉じ % / 節 / 秒 / 木の再スタート | 必ず: 閉じ % / 節 / 秒 / 起こした + 自然 | 閉じ % の差 | 解 (最適との差 %) 既定 / 必ず | 起こした時に新しく固まっていた列 |", "|---|---|---|---|---|---|---|---|"]; G = {}
for (p, t, s, a), d in sorted(R.items(), key=lambda e: (e[0][1], e[0][0], e[0][2])):
    if a != "def" or (p, t, s, "force") not in R: continue
    f = R[p, t, s, "force"]
    if d["bound"] is None or f["bound"] is None: O.append(f"| {short(p)} | {t} | {s} | {d['status']} | {f['status']} | 値なし | | |"); continue
    x, y = pct(p, d["bound"]), pct(p, f["bound"]); g = lambda r: "—" if r["obj"] is None else f"{100 * (r['obj'] - OPT[p]) / max(abs(OPT[p]), 1e-9):.2f}"; ok = lambda r: "解けた " if r["status"] == "optimal" else ""
    fx = "、".join("/".join(l.split("newly fixed ")[1].split(" free")[0].split(" of ")) for l in f["forced"]); G.setdefault(t, []).append((y - x, d["status"] == "optimal", f["status"] == "optimal"))
    O.append(f"| {short(p)} | {t} | {s} | {ok(d)}{x:.1f} / {d['nodes']} / {d['time']:.0f} / {d['natural']} | {ok(f)}{y:.1f} / {f['nodes']} / {f['time']:.0f} / {len(f['forced'])} + {f['natural']} | {y - x:+.1f} | {g(d)} / {g(f)} | {fx} |")
for t, v in G.items(): O.append(f"\n{t}T: {len(v)} 組、上 (+1 点超) {sum(a > 1 for a, *_ in v)}、下 (−1 点超) {sum(a < -1 for a, *_ in v)}、平均 {sum(a for a, *_ in v) / len(v):+.2f} 点、解けた 既定 {sum(b for _, b, _ in v)} / 必ず {sum(c for *_, c in v)}")
(D / "ftab.md").write_text("\n".join(O) + "\n"); print("\n".join(O))
