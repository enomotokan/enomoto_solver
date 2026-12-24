#!/usr/bin/env python3
"""根のカットのループの間に、非同期のスレッドから取り込んだ暫定解を数える (HEAD5 の依頼、SEPCLK の続き)。

使い方: python3 count_async.py <札> <結果.jsonl>
  log の "solving the root LP" から最初の "cut loop done" までの "new incumbent ... [出どころ]" を出どころごとに数え、
  ラウンドの長さ (各ラウンドの行の末尾の経過秒の差) の中央値と平均を出す。
"""
import collections, gzip, json, os, re, statistics, sys

LOGS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "dynparam_20261223", "logs")
tag, res = sys.argv[1], sys.argv[2]
probs = sorted({(json.loads(l)["problem"], json.loads(l)["seed"]) for l in open(res) if json.loads(l)["tag"] == tag})
tot = collections.Counter()
nprob = collections.Counter()
rl_all = []
rows = []
for p, s in probs:
    f = os.path.join(LOGS, f"{tag}_{p}_s{s}_t4_ours.log.gz")
    if not os.path.exists(f):
        continue
    on, cnt, ts, rounds = False, collections.Counter(), [], 0
    for ln in gzip.open(f, "rt", errors="replace"):
        if "MIP: solving the root LP" in ln:
            on = True
        elif on and ln.startswith("MIP: cut loop done"):
            break
        elif on:
            m = re.search(r"new incumbent \S+ at node 0 \([^)]*\) \[(.*)\]", ln)
            if m:
                cnt[m[1]] += 1
            m = re.match(r"MIP: cut round (\d+): \d+ cuts \(of .*\((\d+\.\d+)s\)\s*$", ln)
            if m:
                ts.append(float(m[2]))
                rounds += 1
    rl = [b - a for a, b in zip(ts, ts[1:])]
    rl_all += rl
    tot.update(cnt)
    for k in cnt:
        nprob[k] += 1
    rows.append((p, rounds, statistics.median(rl) if rl else 0.0, dict(cnt)))
print(f"札 {tag}: {len(rows)} 問")
print("最初の根のカットのループの間に取り込んだ暫定解 (出どころ: 回数、出た問題の数):")
for k, v in tot.most_common():
    print(f"  {k:28s} {v:4d}  {nprob[k]} 問")
print(f"ラウンドの長さ (秒): 中央値 {statistics.median(rl_all):.3f}、平均 {statistics.mean(rl_all):.3f}、90% 点 {sorted(rl_all)[int(0.9 * len(rl_all))]:.3f} ({len(rl_all)} 区間)")
print("問題ごと (ラウンドの数、ラウンドの長さの中央値、取り込み):")
for p, r, m, c in rows:
    if c:
        print(f"  {p:22s} {r:3d} {m:.3f}s {c}")
