"""根の LP の中の LCG の壁時計 (lcg.jsonl、既定と LCGZERO=l): python lcgtab.py。時間切れの LP の秒は、LP の始まりから 300 秒まで"""
import json, math, os
W = os.path.dirname(os.path.abspath(__file__)); D = {}
for r in map(json.loads, open(f"{W}/lcg.jsonl")): D.setdefault(r["p"], {})["z" if r["env"] != "-" else "d"] = r
lp = lambda r: r.get("lp_s", 300 - float(r.get("start", 0)))
L = []; n2 = 0
print("| 問題 | LP の秒 | LCG の壁時計 (割合) | 回・手間の秒 | 解・節・閉じた | LCGZERO=l: LP の秒 | LCG の壁時計・回 | 反復 既定 → l |\n|---|---|---|---|---|---|---|---|")
for p, d in sorted(D.items(), key=lambda t: -t[1]["d"].get("lcg_wall", 0) / lp(t[1]["d"])):
    a, b = d["d"], d.get("z"); g = lambda r: ("" if "lp_s" in r else ">") + f"{lp(r):.1f}"; f = a.get("lcg_wall", 0) / lp(a); n2 += f > .2
    print(f"| {p} | {g(a)} | {a.get('lcg_wall', 0):.1f} ({100 * f:.0f}%) | {a.get('lcg_runs')}・{a.get('lcg_cnt', 0):.1f} | {a.get('sols')}・{a.get('learned')}・{a.get('closed')} | {g(b) if b else '-'} | " + (f"{b.get('lcg_wall', 0):.1f}・{b.get('lcg_runs')}" if b else "-") + f" | {a.get('iters')} → {b.get('iters') if b else '-'} |")
    if b: L.append((p, math.log((lp(b) + 1) / (lp(a) + 1)), "lp_s" in a, "lp_s" in b))
l = [x[1] for x in L]; m = sum(l) / len(l); s = math.sqrt(sum((x - m) ** 2 for x in l) / (len(l) - 1) / len(l))
print("\n2 割を超える問題", n2, "/", len(D), "。LCGZERO=l / 既定 の LP の秒 ((秒+1) の比)", f"{math.exp(m):.3f} [{math.exp(m - 2.03 * s):.3f}, {math.exp(m + 2.03 * s):.3f}] n={len(l)}、LP が終わった数", sum(x[2] for x in L), "→", sum(x[3] for x in L))
