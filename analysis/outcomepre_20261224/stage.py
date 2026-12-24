"""前処理・根の秒の比べ。python3 stage.py 切の札 入の札 res.jsonl...
前処理の終わり = 最初の `solving the root LP (T s)` + 入口から求解の時計の始めまでの秒 (`solve returned ... after S (...; E from the entry` の E - S)、
根の終わり = 最初の `TRSTAT: tree start outer T`。どちらも求解の入口からの秒。
木に入らずに最適で終わった組の根の終わりは求解の秒、入る前に時間切れなら上限の秒とみる。
両腕の組ごとの差の和・(秒+10) の相乗平均と、1.5 倍以上かつ 5 秒以上膨らんだ組を出す。"""
import gzip, json, math, re, sys
A, B, R = sys.argv[1], sys.argv[2], {}
for f in sys.argv[3:]:
    for r in map(json.loads, open(f)): R[r["problem"], r["seed"], r["tag"]] = r
def st(r):
    n = f"logs/{r['tag']}_{r['problem']}_s{r['seed']}{'' if r['threads'] == 1 else '_t%d' % r['threads']}_ours.log.gz"
    pre = root = None; off = 0.0
    for l in gzip.open(n, "rt"):
        if pre is None and (m := re.search(r"MIP: solving the root LP \(([\d.]+)s\)", l)): pre = float(m[1])
        if root is None and (m := re.search(r"TRSTAT: tree start outer ([\d.]+)", l)): root = float(m[1])
        if m := re.search(r"solve returned \w+ after ([\d.]+)s .*?([\d.]+)s from the entry", l): off = max(float(m[2]) - float(m[1]), 0.0)
    end = min(r["result"].get("time") or r["tl"], r["tl"])
    return (end if pre is None else pre + off), (end if root is None else root), root is None
P = [(p, s) for p, s, t in R if t == A and (p, s, B) in R]
X = {k: (st(R[*k, A]), st(R[*k, B])) for k in P}
for i, nm in ((0, "前処理"), (1, "根の終わり")):
    a, b = [X[k][0][i] for k in P], [X[k][1][i] for k in P]
    print(f"{nm}: {len(P)} 組、秒の和 {sum(a):.0f} -> {sum(b):.0f}、(秒+10) の比 {math.exp(sum(math.log((y+10)/(x+10)) for x, y in zip(a, b))/len(P)):.3f}、"
          f"膨らんだ {[(*k, round(x, 1), round(y, 1)) for k, x, y in zip(P, a, b) if y > 1.5 * x and y - x > 5]}、縮んだ {[(*k, round(x, 1), round(y, 1)) for k, x, y in zip(P, a, b) if x > 1.5 * y and x - y > 5]}")
print("木の始まりの行がない組 (切・入):", sum(X[k][0][2] for k in P), sum(X[k][1][2] for k in P))
