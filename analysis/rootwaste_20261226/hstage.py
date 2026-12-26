"""HiGHS のログ (logs/h_<問題>_s1_highs.log.gz) から段の時刻を出す: 前処理の秒、根の LP が解けた時刻と反復 (表の 2 行目)、
根を出た時刻 (表で探索したノードが 1 以上になった最初の行)、最後の行"""
import gzip, re, sys
for p in sys.argv[1:]:
    L = gzip.open(f"logs/h_{p}_s1_highs.log.gz", "rt").read().splitlines()
    pre = next((m[1] for l in L if (m := re.search(r"([0-9.]+) \(Presolve\)", l))), "-")
    rows = [l for l in L if re.match(r"^\s*[A-Za-z]?\s+\d+\s+\d+\s+\d+\s+[0-9.]+%", l)]
    def tm(l): return float(re.search(r"([0-9.]+)s\s*$", l)[1])
    def it(l): return int(l.split()[-2])
    first = rows[0] if rows else None; lp = next((l for l in rows if it(l) > 0), None)
    out = next((l for l in rows if int(re.match(r"^\s*[A-Za-z]?\s+(\d+)", l)[1]) > 0), None)
    print(f"{p}: 前処理 {pre} 秒, 表の始め {tm(first) if first else '-'} 秒, 根の LP {tm(lp) if lp else '-'} 秒 ({it(lp) if lp else '-'} 反復), 根を出る {tm(out) if out else 'なし'}, 最後 {tm(rows[-1]) if rows else '-'} 秒")
