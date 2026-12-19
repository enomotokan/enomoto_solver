"""段 3 の計測の腕ごとの、前処理の後の問題の大きさ (親の依頼 2026-12-09 の (B))。run.sh のログ ($LLOG の *.log.gz) から読む。
解くたびに出る `MIP: root LP size: rows R, free columns C, nonzeros Z` と、その後の `DFSBB4: ... root fractional F, integers I` を組にする
(最初の組 = 最初の前処理の後、最後の組 = 再スタートの後の最後の解き直し)。サブ MIP の行は字下げ (`MIP:   `) で出るので数えない。
python3 sizes.py <ログの置き場> [res.jsonl]
出力: 問題ごと・腕ごとの (行, 列, 非零, 整数列, 端数の整数列, 解き直しの数) と、腕ごとの合計・既定との比"""
import gzip, json, os, re, sys
from collections import defaultdict

d = sys.argv[1]
res = sys.argv[2] if len(sys.argv) > 2 else None
re_size = re.compile(r"^MIP: root LP size: rows (\d+), free columns (\d+), nonzeros (\d+)")
re_frac = re.compile(r"^MIP: DFSBB4: .*root fractional (\d+), integers (\d+)")
rows = defaultdict(dict)
for f in sorted(os.listdir(d)):
    m = re.match(r"prelcg_(.+)_t(\d+)_(.+)_s(\d+)\.log\.gz$", f)
    if not m:
        continue
    p, t, arm, s = m.group(1), int(m.group(2)), m.group(3), int(m.group(4))
    solves = []
    cur = None
    with gzip.open(os.path.join(d, f), "rt", errors="replace") as fh:
        for l in fh:
            a = re_size.match(l)
            if a:
                cur = [int(a.group(1)), int(a.group(2)), int(a.group(3)), None, None]
                solves.append(cur)
                continue
            b = re_frac.match(l)
            if b and cur is not None and cur[3] is None:
                cur[3], cur[4] = int(b.group(2)), int(b.group(1))
    if solves:
        rows[(p, t)][arm] = (solves[0], solves[-1], len(solves))
status = {}
if res:
    for l in open(res):
        x = json.loads(l)
        status[(x["problem"], x["threads"], x["arm"])] = (x["result"]["status"], x["result"]["time"])
arms = sorted({a for v in rows.values() for a in v}, key=lambda a: (a != "def", a))
for t in sorted({t for (_, t) in rows}):
    print(f"\n## {t}T\n")
    print("| 問題 | 腕 | 行 | 列 | 非零 | 整数列 | 端数 | 解き直し | 最後の行 | 最後の列 | 最後の端数 | 状態 | 秒 |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    tot = {a: [0] * 5 for a in arms}
    for (p, tt), v in sorted(rows.items()):
        if tt != t:
            continue
        for a in arms:
            if a not in v:
                continue
            f0, fl, k = v[a]
            st = status.get((p, t, a), ("", ""))
            print(f"| {p} | {a} | {f0[0]} | {f0[1]} | {f0[2]} | {f0[3]} | {f0[4]} | {k} | {fl[0]} | {fl[1]} | {fl[4]} | {st[0]} | {st[1] if st[1] == '' else round(st[1], 1)} |")
            for i in range(5):
                tot[a][i] += f0[i] or 0
    print()
    for a in arms:
        b = tot["def"] if "def" in tot else tot[a]
        print(f"- {a}: 行 {tot[a][0]} ({tot[a][0] / max(b[0], 1):.3f})、列 {tot[a][1]} ({tot[a][1] / max(b[1], 1):.3f})、非零 {tot[a][2]} ({tot[a][2] / max(b[2], 1):.3f})、整数列 {tot[a][3]} ({tot[a][3] / max(b[3], 1):.3f})、端数 {tot[a][4]} ({tot[a][4] / max(b[4], 1):.3f})")
