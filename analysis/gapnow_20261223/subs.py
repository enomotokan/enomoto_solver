"""根のサブ MIP の比べ: HiGHS (最適値の解の記号・時刻・サブ MIP の回数と秒と深さ・ヒューリスティックの反復) と、
当方のログ全体 (/home/user/gapnow_full、コミットしない) にある木の前のサブ MIP (自由列・状態・ノード・値・秒)。
  python3 subs.py → subs.md"""
import gzip, json, os, re
D = os.path.dirname(os.path.abspath(__file__)); F = "/home/user/gapnow_full"
SM = re.compile(r"sub-MIP: (\d+) free columns of (\d+), status (\w+), nodes (\d+), objective (\S+), bound (\S+), ([0-9.]+)s, (\d+) LP")
out = ["| 問題 | 主因 | 最適値 | H: 最後の解 (記号・秒・ノード) | H: サブ MIP 回数・秒・最大の深さ | 当: 木の前のサブ MIP (自由列/状態/ノード/値/秒) | 当: 計 秒 | 当: 木に入る時の解 |", "|---|---|---|---|---|---|---|---|"]
import parse
for e in sorted(json.load(open(D + "/summ.json")), key=lambda e: -e.get("w", 0)):
    if e["kind"] != "highs_solved": continue
    p = e["problem"]; H = gzip.open(f"{D}/logs/{p}_highs.log.gz", "rt").read()
    r = [m for m in map(parse.ROW.match, H.splitlines()) if m and m[1]]
    hs = f"{r[-1][1]} {r[-1][13]}s n{r[-1][2]}" if r else "-"
    c = [(float(a), int(b)) for a, b in re.findall(r"subMIP time \[calls\] = ([0-9.]+) \[(\d+)\]", H)]
    dep = re.search(r"Max sub-MIP depth (\d+)", H)
    L = open(f"{F}/{p}_ours.err").read().splitlines(); subs = []; ub = "-"; rb = "-"
    for l in L:
        m = parse.TRS.match(l)
        if m: ub, rb = m[5], m[4]; break
        m = SM.search(l)
        if m: subs.append(m)
    big = [m for m in subs if float(m[7]) >= 0.3 or m[5] != "None"]
    s = "; ".join(f"{m[1]}/{m[3]}/{m[4]}/{m[5].replace('Some(','').rstrip(',)')}/{m[7]}" for m in big[:7])
    sol = c[1] if len(c) > 1 else (0, 0)
    out.append(f"| {p} | {e['cause']} | {e['obj_h']} | {hs} | {sol[1]}・{sol[0]:.1f}s・{dep[1] if dep else '-'} | {s} (全 {len(subs)} 回) | {sum(float(m[7]) for m in subs):.1f} | {ub} |")
open(D + "/subs.md", "w").write("\n".join(out) + "\n"); print("\n".join(out))
