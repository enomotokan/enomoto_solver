# ALNS-CP の秒を、直前の状態行の時刻 (再スタート後は外側の時刻に直す) で 100 秒の窓に分けて足す。改善した回の数も
import gzip, re, sys
for f in sys.argv[1:]:
    off = 0.0; t = 0.0; win = {}; imp = {}
    for ln in gzip.open(f, 'rt', errors='replace'):
        m = re.match(r'TRSTAT: tree start outer ([\d.]+) solve ([\d.]+)', ln)
        if m: off = float(m.group(1)) - float(m.group(2))
        m = re.match(r'MIP:\s+([\d.]+)s nodes', ln)
        if m: t = float(m.group(1)) + off
        m = re.match(r'MIP:   ALNS-CP tid .* improved (\w+) .*\(([\d.]+)s\)', ln)
        if m:
            k = int(t // 100) * 100
            win[k] = win.get(k, 0) + float(m.group(2)); imp[k] = imp.get(k, 0) + (m.group(1) == 'true')
    print(f.split('.')[0], ' '.join(f"{k}:{win[k]:.0f}s/{imp[k]}" for k in sorted(win)))
