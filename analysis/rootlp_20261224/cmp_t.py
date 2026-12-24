"""`CRASH=t` の道筋を既定 (GU3W の種 1、同じ版) と比べる: python3 cmp_t.py <t のログの置き場> <既定のログの置き場>。ノード・LP の反復・目的値の一致と発火の数"""
import glob, gzip, json, os, re, sys
def rd(s):
    r = next((json.loads(l) for l in reversed(s.splitlines()) if l.startswith('{"status"')), {})
    it = re.findall(r'lp_iters +(\d+)', s); w = re.findall(r'root LP work: ([\d.]+) tick-s \((\d+) iters, ([\d.]+)s', s)
    return r, it[-1] if it else None, w[0] if w else None, len(re.findall('ROOTLP_CRASH fired', s))
for f in sorted(glob.glob(sys.argv[1] + '/*.log')):
    p = os.path.basename(f)[:-4]; a, ia, wa, n = rd(open(f, errors='replace').read())
    g = [x for x in glob.glob(f'{sys.argv[2]}/def_*_{p}_s*_ours.log.gz')]
    b, ib, wb, _ = rd(gzip.open(sorted(g)[0], 'rt', errors='replace').read()) if g else ({}, None, None, 0)
    same = (a.get('nodes'), a.get('objective'), ia) == (b.get('nodes'), b.get('objective'), ib)
    print(f"{p:20} 発火 {n} {'一致' if same else '違う'} {a.get('status')}/{b.get('status')} ノード {a.get('nodes')}/{b.get('nodes')} 反復 {ia}/{ib} 根の LP {wa}/{wb} 下界 {a.get('bound')}/{b.get('bound')}")
