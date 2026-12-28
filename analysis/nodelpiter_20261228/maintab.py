"""木の本体の 12 問: python3 maintab.py  主の MIP の木の LP を、当方 (nodelp、解き直しは分ける) と HiGHS (NLP、sub=0・heur=0・rec=0) で並べる"""
import gzip, re, os, json, math
H = "30n20b8 roll3000 qiu neos-911970 timtab1 blp-ar98 ns1830653 rococoC10-001000 supportcase33 satellites2-60-fs map10 bnatt400".split()
print("| 問題 | 当方 LP 数・反復/LP・ms・行 | HiGHS LP 数・反復/LP・ms・行 | 反復の比 | ms の比 | ms/反復 の比 | 当方のノードの LP の秒 (120 秒中) 本体 軽/重・サブ 軽/重 | 終わり 当方 / HiGHS |\n|---|---|---|---|---|---|---|---|")
LR = []
for p in H:
    n = it = 0; s = 0.0; rows = 0; nl = {}; res = {}
    for l in gzip.open(f"logs_m/{p}_ours.log.gz", "rt", errors="replace"):
        m = re.search(r"MIP: nodelp tid 0 (dive|queue|pool|sibling): n (\d+) .*?rows ([\d.]+) .*total iters (\d+) secs ([\d.]+)", l)
        if m: n += int(m[2]); it += int(m[4]); s += float(m[5]); rows += int(m[2]) * float(m[3])
        m = re.match(r"NLSUB (.+?) n (\d+) iters (\d+) secs (\S+)", l)
        if m: nl[m[1]] = float(m[4])
        if l.startswith("{"): res = json.loads(l)
    hn = hi = hr = 0; hs = 0.0; hd = ""
    for l in gzip.open(f"logs_m/{p}_highs.log.gz", "rt", errors="replace"):
        i = l.find("NLP d ")
        if i >= 0:
            t = l[i:].split(); d = dict(zip(t[1::2], t[2::2]))
            if d.get("sub") == "0" and d["heur"] == "0" and d["rec"] == "0": hn += 1; hi += int(d["it"]); hs += float(d["secs"]); hr += int(d["rows"])
        if l.startswith("HDIAG"): q = l.split(); hd = f"{'最適' if q[2]=='7' else '切れ'} {float(q[4]):.6g} [{float(q[6]):.6g}] {float(q[10]):.0f}s n{q[8]}"
    a = (it / n, 1e3 * s / n) if n else None; b = (hi / hn, 1e3 * hs / hn) if hn else None
    r = (a[0] / b[0], a[1] / b[1]) if a and b and b[0] else None
    if r: LR.append(r)
    print(f"| {p} | " + (f"{n}・{a[0]:.0f}・{a[1]:.2f}・{rows/n:.0f}" if a else "なし") + " | " + (f"{hn}・{b[0]:.0f}・{b[1]:.2f}・{hr/hn:.0f}" if b else "なし") + " | " + (f"{r[0]:.2f} | {r[1]:.2f} | {r[1]/r[0]:.2f}" if r else "- | - | -") + " | " + " ".join(f"{nl.get(k, 0):.1f}" for k in ("main light", "main heavy", "sub light", "sub heavy")) + f" | {res.get('status')} {res.get('objective')} [{(res.get('bound') or 0):.6g}] {res.get('time', 0):.0f}s n{res.get('nodes')} / {hd} |")
print("幾何平均 反復", round(math.exp(sum(math.log(x) for x, _ in LR) / len(LR)), 2), "ms", round(math.exp(sum(math.log(y) for _, y in LR) / len(LR)), 2), len(LR), "問")
