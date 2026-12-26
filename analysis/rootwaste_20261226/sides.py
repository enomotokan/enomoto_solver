"""片側だけで解いた根の LP の反復ごとの主の実行不能の数 (ITERLOG の inf=) を、尺度つき (sd_scalef) と尺度なし (sd_g5off) で並べる。
python3 sides.py 問題...  → 問題ごとに: 両側の反復の数と秒、反復の割合 (各側の総反復に対する %) ごとの inf、
「反復 k で inf の少ない側が最後に勝つ (先に終わる) 側か」が当たり始める k (交互に解くときの、反復の数で比べた途中の判定の見込み)"""
import gzip, json, re, sys
from pathlib import Path
R = {}
for l in open("res_rlp.jsonl"):
    r = json.loads(l); R[(r["tag"], r["problem"])] = r
def series(tag, p):
    f = Path("logs") / f"rlp_{tag}_{p}.log.gz"
    if not f.exists(): return None
    s = []; cur = []
    for l in gzip.open(f, "rt"):
        if l.startswith("ITERLOG it="):
            m = re.match(r"ITERLOG it=(\d+) .* inf=(\d+)", l)
            if m:
                it = int(m[1])
                if it == 0 and cur: s.append(cur); cur = []
                cur.append(int(m[2]))
    if cur: s.append(cur)
    return max(s, key=len) if s else None  # 一番長い求解を根の LP とみる
for p in sys.argv[1:]:
    a, b = series("sd_scalef", p), series("sd_g5off", p)
    ra, rb, rd = R.get(("sd_scalef", p)), R.get(("sd_g5off", p)), R.get(("sd_def", p))
    g = lambda r: r and r["root_lp"] and (r["root_lp"]["log_secs"], r["root_lp"]["iters"])
    print(f"== {p}: 既定 {g(rd)} 尺度つきだけ {g(ra)} 尺度なしだけ {g(rb)}  (秒, 反復)")
    if not a or not b: print("   ITERLOG なし"); continue
    win = "scaled" if len(a) < len(b) else "unscaled"
    n = min(len(a), len(b)); right_from = None
    for k in range(1, n):
        lead = "scaled" if a[k] < b[k] else ("unscaled" if b[k] < a[k] else None)
        if lead != win: right_from = None
        elif right_from is None: right_from = k
    for q in (0.05, 0.1, 0.25, 0.5):
        k = int(q * n)
        print(f"   反復 {k:7d} ({int(q*100)}% of 短い側): inf 尺度つき {a[k]:7d} 尺度なし {b[k]:7d}")
    print(f"   勝つ側 {win} (反復 {len(a)} 対 {len(b)})。反復 k で inf の少ない側 = 勝つ側 が、以後ずっと続くのは k = {right_from} ({right_from and round(100*right_from/n,1)}% of 短い側) から")
