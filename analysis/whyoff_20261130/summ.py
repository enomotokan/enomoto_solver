# whyoff のログの要約: ALNS-CP の秒・回数、最後の下界、状態行の lp_rows の平均、ノードの LP の秒
import gzip, re, sys
for f in sys.argv[1:]:
    alns_t = 0.0; alns_n = 0; rows = []; lb = None; last = None; rst = 0
    for ln in gzip.open(f, 'rt', errors='replace'):
        m = re.match(r'MIP:   ALNS-CP tid .*\(([\d.]+)s\)', ln)
        if m: alns_t += float(m.group(1)); alns_n += 1
        m = re.match(r'MIP:\s+([\d.]+)s nodes\s+(\d+) .* lb ([\d.e+-]+) ub ([\d.e+-]+) .*lp_rows (\d+)', ln)
        if m: rows.append(int(m.group(5))); lb = m.group(3); last = m.group(1)
        if 'restart 1 (' in ln: rows_pre = rows[:]; rows = []; rst = 1
    mr = sum(rows) / max(len(rows), 1)
    print(f"{f.split('.')[0]:34s} alns {alns_n:4d} calls {alns_t:7.1f}s  last-solve lb {lb} (t {last})  mean lp_rows {mr:7.1f}")
