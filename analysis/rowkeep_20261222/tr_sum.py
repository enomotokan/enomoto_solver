"""戻した行の行方 (ENOMOTO_MIP_ROWKEEP_TRACE の RKT の行、logs_tr/): python analysis/rowkeep_20261222/tr_sum.py
行 (プールの鍵) ごとに、外した (rm)・戻った (back pool / back sep)・戻して最初に見た LP で張り付いた (tight) か緩んだ (slack) か・見る前に消えた (drop)
を時間の順に並べ、戻った 1 回ごとに次を数える:
- 戻した後の最初の観測が tight / slack / 見る前に消えた (drop) / 観測なし
- 戻してから次に外されるまでのノード数 (また外されたなら)。その分布 (四分位) と、最初の観測ごとの、また外された割合
- 戻った行の回数の分布 (1 本の行が何回戻るか)"""
import gzip, re, statistics
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
pat = re.compile(r"RKT (\S+) (\d+) ([0-9a-f]{16})(.*)")
print("| 問題 | 種 | 外した | 戻った (プール / 分離) | 戻した後の最初の観測 tight / slack / 見る前に消えた / なし | また外された割合 (tight の後 / slack の後) | 戻ってから次に外されるまでのノード数 (25% / 50% / 75%) | 2 回以上戻った行の割合 (戻った行のうち) |")
print("|---|---|---|---|---|---|---|---|")
for f in sorted((D / "logs_tr").glob("*.log.gz")):
    m = re.match(r"(.+)_rkt_t1_s(\d+)\.log\.gz", f.name)
    p, s = m[1], m[2]
    ev = defaultdict(list)
    for l in gzip.open(f, "rt"):
        if not l.startswith("RKT "): continue
        g = pat.match(l)
        if not g: continue
        kind, node, key, rest = g[1], int(g[2]), g[3], g[4]
        if kind == "back": kind = "back_" + rest.split()[0]
        elif kind not in ("rm", "add", "drop"): kind = "obs_" + rest.split()[-1]
        ev[key].append((kind, node))
    nrm = sum(1 for v in ev.values() for k, _ in v if k == "rm")
    nb = {"pool": 0, "sep": 0}
    first = defaultdict(int); again = defaultdict(lambda: [0, 0]); gaps = []; backs = []
    for key, v in ev.items():
        nback = 0
        for i, (k, n) in enumerate(v):
            if not k.startswith("back_"): continue
            nback += 1
            nb[k[5:]] += 1
            obs = "なし"
            nxt_rm = None
            for k2, n2 in v[i + 1:]:
                if k2.startswith("back_"): break
                if obs == "なし" and k2.startswith("obs_"): obs = k2[4:]
                if obs == "なし" and k2 == "drop": obs = "drop"
                if k2 == "rm":
                    nxt_rm = n2; break
            first[obs] += 1
            again[obs][1] += 1
            if nxt_rm is not None:
                again[obs][0] += 1
                gaps.append(nxt_rm - n)
        if nback: backs.append(nback)
    q = statistics.quantiles(gaps, n=4) if len(gaps) >= 4 else [0, 0, 0]
    fr = lambda o: f"{again[o][0] / again[o][1]:.2f}" if again[o][1] else "-"
    tot = sum(first.values())
    print(f"| {p} | {s} | {nrm} | {nb['pool']} / {nb['sep']} | {first['tight']} / {first['slack']} / {first['drop']} / {first['なし']} (計 {tot}) | {fr('tight')} / {fr('slack')} | "
          f"{q[0]:.0f} / {q[1]:.0f} / {q[2]:.0f} | {sum(1 for b in backs if b >= 2) / max(len(backs), 1):.2f} |")
