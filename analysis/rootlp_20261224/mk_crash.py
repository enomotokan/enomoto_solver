"""ENOMOTO_MIP_ROOTLP_CRASH=1 の作業表 (run_ab.py の形、300 秒、2 腕を続けて)。リポジトリの根で python3 analysis/rootlp_20261224/mk_crash.py
- jobs_crash_t4.json: P58 全部・4T・種 1
- jobs_crash_t1.json: P58 のうち crash_p58.txt で当てはまる列があった問題だけ・1T・種 1 (0 の問題は道筋が同じ)
- jobs_crash6.json: 根の LP が重く、当てはまる 6 問・1T 種 2・3 と 4T 種 1"""
import json, re
D = 'analysis/rootlp_20261224/'
P58 = json.load(open('analysis/tickscan_20261224/p58.json'))
P58 = list(P58)
hit = {l.split(' | ')[0] for l in open(D + 'crash_p58.txt') if any(int(k) for k in re.findall(r'CRASH: (\d+)', l))}
SIX = ['supportcase42', 'thor50dday', 'neos-873061', 'savsched1', 'irish-electricity', 's250r10']
def mk(ps, runs, tag, f):
    o = []
    for th, s in runs:
        for i, p in enumerate(ps):
            a = [[p, 'ours', s, 300, f'def_{tag}t{th}', {'THREADS': th}], [p, 'ours', s, 300, f'crash_{tag}t{th}', {'ENOMOTO_MIP_ROOTLP_CRASH': '1', 'THREADS': th}]]
            o += a if (i + s) % 2 else a[::-1]
    json.dump(o, open(D + f, 'w')); print(f, len(o), len(ps))
mk(P58, [(4, 1)], 'p58', 'jobs_crash_t4.json')
mk([p for p in P58 if p in hit], [(1, 1)], 'p58', 'jobs_crash_t1.json')
mk(SIX, [(1, 2), (1, 3), (4, 1)], 'six', 'jobs_crash6.json')
