"""やり直しの得 (次の木の始め − 段の終わり、閉じ % の点) と手間、直前の木の伸びの速さ (段の後ろ半分、点/秒) を並べる: python3 frate.py → frate.md。得/手間が木の速さより大きい回 = やり直しが木より割が良かった回。fwhy.md の文字列から作る。"""
import re
from common import *
O = ["| 問題 | T | 種 | 段 | 前の木: 点 / 秒 (速さ) | やり直し: 点 / 秒 (速さ) | 割が良い | 次の木: 点 / 秒 (速さ) |", "|---|---|---|---|---|---|---|---|"]; W = {}
for l in open(D / "fwhy.md"):
    c = [x.strip() for x in l.split("|")]
    if len(c) < 7 or c[4] != "force": continue
    P = [(float(a), float(b), float(s), float(r or 0)) for a, b, n, s, r in re.findall(r"(-?[\d.]+) → (-?[\d.]+) \((\d+)節、(\d+)s(?:、(-?\d+)s)?", c[5])]
    if any(not -1 <= x <= 100.5 for p in P for x in p[:2]): W.setdefault((c[2], "読めない"), []).append(c[1]); continue
    for i in range(len(P) - 1):
        a, b, s, r = P[i]; a2, b2, s2, _ = P[i + 1]; j = a2 - b; v = (b - a) / max(s, 1); w = j / max(r, 1); W.setdefault((c[2], i + 1), []).append((w > v, j, c[1]))
        O.append(f"| {c[1]} | {c[2]} | {c[3]} | {i+1} | {b-a:.1f} / {s:.0f} ({v:.2f}) | {j:+.1f} / {r:.0f} ({w:+.2f}) | {'○' if w > v else ''} | {b2-a2:.1f} / {s2:.0f} ({(b2-a2)/max(s2,1):.2f}) |")
O.append("")
for k, v in sorted(W.items(), key=str): O.append(f"- {k[0]}T {k[1]}: " + ("、".join(v) if k[1] == "読めない" else f"{len(v)} 回、割が良い {sum(x[0] for x in v)}、得の中央 {sorted(x[1] for x in v)[len(v)//2]:+.1f} 点、1 点超の得: {'、'.join(sorted({x[2] for x in v if x[1] > 1}))}"))
(D / "frate.md").write_text("\n".join(O) + "\n"); print("\n".join(O))
