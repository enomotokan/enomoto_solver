"""際どい実行不能の確かめ直し (`lpinf_fresh_check`) の手間: python fresh.py。経過の行の node_iters のうち first でない分が 5000 を超えて伸びた区間の反復と秒 (目安。カットの後の解き直しも入る)。"""
import gzip, re
from pathlib import Path
for f in sorted(Path("logs").glob("*_ours.log.gz")):
    s = gzip.open(f, "rt", errors="replace").read()
    c = re.findall(r"checked with a fresh LP (\d+) no conclusion (\d+)", s)
    if not c or int(c[-1][0]) == 0: continue
    P = None; big = bs = 0
    for m in re.finditer(r"^MIP: +([\d.]+)s nodes +(\d+) .*?node_iters (\d+) \(first (\d+)", s, re.M):
        t, i, g = float(m[1]), int(m[3]), int(m[4])
        if P and (i - P[1]) - (g - P[2]) > 5000: big += (i - P[1]) - (g - P[2]); bs += t - P[0]
        P = (t, i, g)
    print(f.name[:-15], f"確かめ {c[-1][0]} 結論なし {c[-1][1]} 反復 {big} / 全体 {P[1] if P else 0} 秒 {bs:.0f}")
