"""recut 段 1 の追加 (HEAD5 の依頼): (b) プールの既存のカットを全部、深いノードの LP に戻したとき。python3 tab_b.py res_s1_*.jsonl
各 (問題, 時点) の深いノード 40 個 (書き出した時点で深さの深い順) について:
- 閉: b の LP が刈りの上限以上 (または実行不能) になったノードの数。
- 伸び: 閉じなかったノードで、(b の LP − 木での下界 (親の LP)) ÷ (刈りの上限 − 木の下界) の中央値。
- 行: b の LP の行 (問題の行 + プールのカット) と問題の行。
- 秒/ノード: b でノード 1 個の伝播と LP にかかった秒の中央値 (logs/ の RECUTEVAL の行)。木: 書き出しの求解のその時点までの秒 ÷ ノード数 (根を含む)。"""
import gzip, json, re, statistics as st, sys
from pathlib import Path
D = Path(__file__).resolve().parent
rows = [json.loads(l) for f in sys.argv[1:] for l in open(f)]
print("| 問題 | 時点 | プール | 行 b / 問題 | 閉 b / 40 | 伸び (中央、間に対し) | 秒/ノード b | 秒/ノード 木 |")
print("|---|---|---|---|---|---|---|---|")
for r in sorted((r for r in rows if r["arm"] == "b"), key=lambda r: (r["problem"], r["t"])):
    i = r["info"]; co, lb = i["cutoff"], i["tree_lb"]
    log = D / "logs" / f"{r['problem']}_s{r['seed']}_t{r['t']}_b.log.gz"
    lbs, secs = [], []
    if log.exists():
        for m in re.finditer(r"^MIP: RECUTEVAL node \d+ depth \d+ lb (\S+) lp \S+ \(\S+\) (\S+)s", gzip.open(log, "rt").read(), re.M):
            lbs.append(float(m[1]) if m[1] != "null" else float("nan")); secs.append(float(m[2]))
    nd = r["nodes"]
    cl = [x == float("inf") or (co is not None and x >= co) for x in nd]
    gap = (co - lb) if co is not None else None
    up = [(x - y) / gap for x, y, c in zip(nd, lbs, cl) if not c and gap and y == y]
    tree = i["t"] / max(i["nodes_done"], 1)
    print(f"| {r['problem']} | {r['t']} | {i['pool']} | {r['rows']} / {i['m']} | {sum(cl)} / {len(nd)} | {st.median(up) if up else float('nan'):+.3f} | "
          f"{st.median(secs) if secs else float('nan'):.3f} | {tree:.4f} |")
