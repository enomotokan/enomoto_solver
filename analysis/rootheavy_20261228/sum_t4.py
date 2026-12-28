"""res_mip.jsonl と logs/t4_*.log.gz から、段の終わりの時刻 (プロセスの始めからの秒) と、段ごとの秒を出す。python3 sum_t4.py"""
import gzip, json, os, re
H = os.path.dirname(os.path.abspath(__file__))
KEYS = [("前処理", r"MIP: solving the root LP"), ("根の LP", r"MIP: root LP -?[\d.]+e"), ("カット", r"MIP: cut loop done"),
        ("根の解探し", r"MIP: after root heuristics"), ("木の前", r"MIP: tree search with")]
print("| 問題 | 結果 | 前処理 | 根の LP | カット (回) | 根の解探し | 木の前の残り | 木 | 計 |\n|---|---|---|---|---|---|---|---|---|")
det = []
for l in open(H + "/res_mip.jsonl"):
    r = json.loads(l); p = r["p"]; t = {}; cuts = []; lcg = []; sub = 0
    for s in gzip.open(f"{H}/logs/t4_{p}.log.gz", "rt", errors="replace"):
        m = re.match(r" *([\d.]+) (.*)", s)
        if not m: continue
        for k, e in KEYS:
            if k not in t and re.search(e, m[2]): t[k] = float(m[1])
        if "木の前" not in t:
            c = re.search(r"cut round (\d+): (\d+) cuts .*sep ([\d.]+)s, LP (\d+) iters", m[2])
            if c: cuts.append((float(m[1]), *c.groups()))
            if re.search(r"ROOTLCG|PRELCG round|RACE|G5SEQ|root LP race|ipm|IPM", m[2]): lcg.append(s.rstrip()[:230])
    prev = 0; row = []
    for k, _ in KEYS:
        if k in t: row.append(f"{max(t[k] - prev, 0):.0f}"); prev = max(prev, t[k])
        else: row.append("—")
    row[2] += f" ({len(cuts)})"
    b = r["result"]
    print(f"| {p} | {b['status']} obj {b['objective']} 下界 {b['bound']:.6g} n{b['nodes']} | " + " | ".join(row) + f" | {r['wall'] - prev:.0f} | {r['wall']:.0f} |")
    det.append((p, t, cuts, lcg))
for p, t, cuts, lcg in det:
    print(f"\n## {p}\n区切り: {t}")
    for c in cuts: print("  カットの終わり %.0f 秒: 回 %s、%s 本、分離 %s 秒、LP %s 反復" % c)
    for s in lcg[:12]: print("  " + s)
