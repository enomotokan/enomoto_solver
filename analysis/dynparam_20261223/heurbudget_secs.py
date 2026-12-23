"""試作 G: 根のダイビング・FP に使った秒と、根の時間・全体の時間に占める割合を、ログごとに並べる (heurbudget.md 3 節)。
python3 heurbudget_secs.py ログの一覧のファイル。秒は `root heuristic <種>: found/none (秒)` の行の秒 (外側の求解の根だけ、サブ MIP の中は出ない)。
根の時間は `after the root heuristics` の行か最初の `node` の行の秒の代わりに、最後の `root heuristic` の行の時刻 (解いた秒) を使う"""
import re, sys, gzip, collections
R = collections.defaultdict(list)
for f in (l.strip() for l in open(sys.argv[1])):
    L = (gzip.open(f, "rt", errors="replace") if f.endswith(".gz") else open(f, errors="replace")).read().splitlines()
    dive = pump = 0.0; nd = 0; total = None; first = None; root_end = None
    for l in L:
        m = re.search(r"root heuristic (fractional diving|vector length diving|coefficient diving|feasibility pump): (?:found|none) \(([\d.]+)s\)", l)
        if m:
            if "pump" in m.group(1): pump += float(m.group(2))
            else: dive += float(m.group(2)); nd += 1
        m = re.search(r"ROOTLCG: after the root heuristics: .*?([\d.]+)s\)$", l)
        if m: root_end = float(m.group(1))
        m = re.search(r"solve returned \w+ after ([\d.]+)s", l)
        if m: total = float(m.group(1))
        m = re.search(r"new incumbent .*\(([\d.]+)s\)", l)
        if m and first is None: first = float(m.group(1))
    if nd:
        p = re.sub(r"_(ours|def).*", "", f.split("/")[-1])
        R[p].append((round(dive, 2), round(pump, 2), root_end, total, first))
print("問題 | ログ | ダイビングの秒 (平均) | FP の秒 (平均) | 根の終わり (平均) | 全体 (平均) | ダイビング ÷ 根 | ダイビング ÷ 全体")
for p, v in sorted(R.items()):
    a = lambda i: sum(x[i] for x in v if x[i] is not None) / max(1, sum(1 for x in v if x[i] is not None))
    d, fp, re_, tt = a(0), a(1), a(2), a(3)
    print(f"{p} | {len(v)} | {d:.2f} | {fp:.2f} | {re_:.1f} | {tt:.1f} | {d / re_ if re_ else float('nan'):.3f} | {d / tt if tt else float('nan'):.4f}")
