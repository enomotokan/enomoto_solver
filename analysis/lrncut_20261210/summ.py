"""LRNCUT 段 1 のまとめ: python summ.py res_*.jsonl → 標準出力。
行の keep の `LRNDIAG round r: {...}` (src/mip/lrncut.rs) を読み、印ごとに問題を足す。種類は
bin = 0-1 の節 [Global, Below(U), 印なし]、gen = 一般の境界の文字を含む節 (同じ 3 つ。cut は「LP 解が節の禁じる箱の中」)、wrow = ROOTLPP w の証明の行。
各種類は [本数, LP 解を切る本数, 効きの平均, 平行度の平均, 非零の平均] (平均は切るものだけ)。
問題ごとに、周の中で切る本数の最大と、最後の周の本数を取り、全問の和・切るものがあった問題の数・効き・平行度の (本数で重みをつけた) 平均を出す。"""
import json, sys
from collections import defaultdict
rows = [json.loads(l) for f in sys.argv[1:] for l in open(f) if l.strip()]
by = defaultdict(list)
for r in rows:
    by[r["tag"]].append(r)
KINDS = [("bin", 0, "0-1 Global"), ("bin", 1, "0-1 Below"), ("bin", 2, "0-1 印なし"), ("gen", 0, "一般 Global"), ("gen", 1, "一般 Below"), ("gen", 2, "一般 印なし"), ("wrow", None, "w の行")]
for tag, rs in sorted(by.items()):
    print(f"== {tag}: 問題 {len(rs)} (根のカットの周の行がある問題 {sum(1 for r in rs if any(k.startswith('LRNDIAG') for k in r['keep']))})")
    for kind, i, name in KINDS:
        tot_last = tot_maxcut = probs_cut = 0
        effw = parw = nnzw = 0.0
        wsum = 0
        for r in rs:
            ds = [json.loads(k.split(": ", 1)[1]) for k in r["keep"] if k.startswith("LRNDIAG")]
            if not ds:
                continue
            v = [d[kind] if i is None else d[kind][i] for d in ds]
            tot_last += v[-1][0]
            mc = max(x[1] for x in v)
            tot_maxcut += mc
            if mc > 0:
                probs_cut += 1
                best = max(v, key=lambda x: x[1])
                effw += best[2] * best[1]
                parw += best[3] * best[1]
                nnzw += best[4] * best[1]
                wsum += best[1]
        w = max(wsum, 1)
        print(f"  {name:10s} 最後の周の本数の和 {tot_last:7d}  周の中で切る本数の最大の和 {tot_maxcut:6d}  切るものがあった問題 {probs_cut:3d}  "
              f"効き {effw / w:.4f}  平行度 {parw / w:.3f}  非零 {nnzw / w:.1f}")
