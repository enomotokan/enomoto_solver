"""一覧 (step1.json) の問題の HiGHS の MIP のログから、根の LP の終わり (下界が有限で LpIters > 0 の最初の行) の反復と秒を拾う。
前の FJ などを含む時刻なので目安 (bighighs_20261201 の stages.py と同じ読み方)。"""
import glob, gzip, json, re
ps = json.load(open('step1.json'))
def num(s): return float(re.sub('[^0-9.]', '', s)) * (1000 if s.endswith('k') else 1)
for p in ps:
    for f in sorted(set(glob.glob(f'../*/logs/*{p}*highs*'))):
        try: L = (gzip.open(f, 'rt') if f.endswith('.gz') else open(f)).read().splitlines()
        except (OSError, UnicodeDecodeError): continue
        for l in L:
            m = re.match(r'^\s*[A-Za-z]?\s+\d+\s+\d+\s+\d+\s+[\d.]+%\s+(\S+)\s+(\S+)\s+\S+\s+\d+\s+\d+\s+\d+\s+(\d+k?)\s+([\d.]+)s$', l)
            if m and 'inf' not in m[1] and num(m[3]) > 0:
                print(p, f[3:].split('/')[0], f.split('/')[-1], '反復', m[3], '秒', m[4], '下界', m[1]); break
