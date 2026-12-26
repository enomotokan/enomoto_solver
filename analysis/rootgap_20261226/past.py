"""過去のログ (git にある analysis/ の *.log・*.err など) から、根の段の秒を問題ごとに数える。python3 past.py > past.txt
段: lpp = ROOTLPP の秒、rr = OBJPROBE r の乱択丸めの秒の和、ir = 内点の丸め。割合は「solve returned … after」の秒に対するもの。問題ごとに、終わりの行のあるログの割合の中央値を採る。
版・腕・時間の上限・台の混み方が混ざるので、割合だけを読む"""
import collections, gzip, os, re, statistics as st, subprocess
fs = [f for f in subprocess.run(["git", "ls-files", "analysis"], capture_output=True, text=True).stdout.split("\n") if re.search(r"\.(log|err|txt|out)(\.gz)?$", f)]
known = {re.sub(r"\.mps(\.gz)?$", "", x) for d in (".miplib_cache", "/home/user/mps_bench") if os.path.isdir(d) for x in os.listdir(d)}
SINCE = "20261222"  # 古い版にはこれらの段がないので、日付の新しい置き場所だけ
R = collections.defaultdict(list); n = 0
for f in fs:
    d = re.search(r"_(2026\d{4})", f)
    if not os.path.exists(f) or not d or d[1] < SINCE: continue
    try: s = (gzip.open if f.endswith(".gz") else open)(f, "rt", errors="replace").read()
    except Exception: continue
    m = re.findall(r"solve returned \w+ after ([\d.]+)s", s)
    if len(m) != 1 or "MIP: root LP" not in s: continue
    b = os.path.basename(f); p = max((k for k in known if k and k in b), key=len, default=None)
    if not p: continue
    T = float(m[0]); n += 1
    if T < 10: continue
    L = [(float(a), int(c), int(d), float(x) - float(y)) for c, d, y, x, a in re.findall(r"ROOTLPP: LP probing \d+ rounds, (\d+) columns probed \(\d+ LPs, (\d+) at the iteration limit \d+\), \d+ fixed, LP (\S+) -> (\S+), infeasible \w+ \(([\d.]+)s\)", s)]
    rr = [(float(t), hit) for hit, t in re.findall(r"OBJPROBE r: round \d+: randomized rounding (\w+) \(incumbent .*?, ([\d.]+)s, [\d.]+s\)", s)]
    ir = [float(x) for x in re.findall(r"root heuristic interior rounding: \w+ \(([\d.]+)s\)", s)]
    R[p].append((T, sum(x[0] for x in L) / T, sum(t for t, _ in rr) / T, sum(ir) / T, sum(x[1] for x in L), sum(x[2] for x in L), len(rr), sum(h != "none" for _, h in rr)))
print(f"ログ {n} 本、10 秒以上の求解のある問題 {len(R)}")
Q = {p: [st.median(x[i] for x in v) for i in range(8)] + [len(v)] for p, v in R.items()}
for i, nm in ((1, "根の LP プロービング (ROOTLPP)"), (2, "毎ラウンドの乱択丸め (OBJPROBE r)"), (3, "内点の丸め")):
    print(f"\n## {nm}: 割合 5% 以上 {sum(q[i] >= .05 for q in Q.values())} 問、10% 以上 {sum(q[i] >= .1 for q in Q.values())} 問、20% 以上 {sum(q[i] >= .2 for q in Q.values())} 問\n| 問題 | 割合 | 求解の秒 | 列 / 反復の上限で止まった LP | 丸めの回数 / 当たり | 本 |\n|---|---|---|---|---|---|")
    for p, q in sorted(Q.items(), key=lambda x: -x[1][i])[:20]:
        if q[i] >= .05: print(f"| {p} | {100 * q[i]:.0f}% | {q[0]:.0f} | {q[4]:.0f} / {q[5]:.0f} | {q[6]:.0f} / {q[7]:.0f} | {q[8]} |")
