"""CWREFIT 段 0 の集計: 0a (既定の衝突の点数の内訳) と 0b (腕 a・b・c 対 def)。

使い方: python stage0.py [res_*.jsonl ...]  (省略時はこの組の res_t*_s*.jsonl をすべて)

- 0a: def の行の confbump の行から、解析ごとの長さ・衝突の無い解析・最大長を超える説明の点数の割合を問題ごとに出し、分位を示す。
  注: confbump の行は tid 0 の最後の出力で、再スタート前や sub-MIP の部分のことがある (feat_end と同じ注意)。
- 0b: 問題・種・スレッドごとに log((t_arm+1)/(t_def+1)) (解けなければ t = 制限時間)。スレッドごとと合わせて、
  平均と t 分布の 95% 区間 (問題・種の組を標本とする)、比の幾何平均、解けた数、答えの食い違い (最適値の差) を出す。
"""
import glob
import json
import math
import os
import re
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))

# 両側 95% の t 値 (自由度 1..30、それより大きければ 1.96 に近づける)
T95 = [12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228, 2.201, 2.179, 2.160, 2.145, 2.131,
       2.120, 2.110, 2.101, 2.093, 2.086, 2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042]


def t95(df):
    if df <= 0:
        return float('nan')
    if df <= 30:
        return T95[df - 1]
    return 1.96 + 2.4 / df


def mean_ci(xs):
    n = len(xs)
    if n == 0:
        return float('nan'), float('nan'), float('nan')
    m = sum(xs) / n
    if n == 1:
        return m, float('nan'), float('nan')
    v = sum((x - m) ** 2 for x in xs) / (n - 1)
    h = t95(n - 1) * math.sqrt(v / n)
    return m, m - h, m + h


def load(files):
    rows = []
    for f in files:
        for l in open(f):
            l = l.strip()
            if l:
                rows.append(json.loads(l))
    return rows


def solved(r):
    return r['status'] == 'optimal'


def eff_time(r):
    return r['time'] if solved(r) else r['tl']


def parse_cb(s):
    if not s:
        return None
    d = {}
    m = re.search(r'analyses with bumps (\d+), mean length ([\d.]+), without conflict (\d+) \(bumps (\d+)\), longer than max length (\d+) (\d+)', s)
    if not m:
        return None
    d['n'] = int(m.group(1))
    d['meanlen'] = float(m.group(2))
    d['nocf'] = int(m.group(3))
    d['nocf_len'] = int(m.group(4))
    d['long'] = int(m.group(5))
    d['maxlen'] = int(m.group(6))
    m = re.search(r'mass share without conflict ([\d.]+), longer than max length ([\d.]+)', s)
    d['mass_nocf'] = float(m.group(1))
    d['mass_long'] = float(m.group(2))
    m = re.search(r'mass share \[([^\]]*)\]', s)
    d['mass_hist'] = [float(x) for x in m.group(1).split(',')]
    return d


def q(xs, p):
    xs = sorted(xs)
    if not xs:
        return float('nan')
    k = (len(xs) - 1) * p
    i = int(k)
    j = min(i + 1, len(xs) - 1)
    return xs[i] + (xs[j] - xs[i]) * (k - i)


def stage0a(rows):
    print('== 0a: 既定 (def) の衝突の点数の内訳 (問題・種・スレッドごと、解析が 1 回以上ある行) ==')
    for th in sorted({r['th'] for r in rows}):
        ds = []
        for r in rows:
            if r['cfg'] != 'def' or r['th'] != th:
                continue
            d = parse_cb(r.get('confbump'))
            if d and d['n'] > 0:
                ds.append((r['problem'], r['seed'], d))
        if not ds:
            continue
        print(f'-- {th}T: {len(ds)} 行')
        for key, lab in [('meanlen', '平均の長さ'), ('mass_long', '最大長を超える説明の点数の割合'),
                         ('mass_nocf', '衝突の無い解析の点数の割合')]:
            xs = [d[key] for _, _, d in ds]
            print(f'  {lab}: 分位 10/25/50/75/90% = ' + ' / '.join(f'{q(xs, p):.3g}' for p in (0.1, 0.25, 0.5, 0.75, 0.9)))
        xs = [d['long'] / d['n'] for _, _, d in ds]
        print('  最大長を超える解析の割合: 分位 10/25/50/75/90% = ' + ' / '.join(f'{q(xs, p):.3g}' for p in (0.1, 0.25, 0.5, 0.75, 0.9)))
        xs = [d['nocf'] / d['n'] for _, _, d in ds]
        print('  衝突の無い解析の割合: 分位 10/25/50/75/90% = ' + ' / '.join(f'{q(xs, p):.3g}' for p in (0.1, 0.25, 0.5, 0.75, 0.9)))
        tot = [0.0] * 14
        for _, _, d in ds:
            for i, x in enumerate(d['mass_hist']):
                tot[i] += x / len(ds)
        print('  長さの桶ごとの点数の割合 (問題の平均、桶 0,1,2,3-4,5-8,...): ' + ' '.join(f'{x:.3f}' for x in tot))
        top = sorted(ds, key=lambda t: -t[2]['mass_long'])[:8]
        print('  最大長を超える点数の割合の上位: ' + ', '.join(f"{p}/s{s} {d['mass_long']:.2f} (len {d['meanlen']:.0f}, max {d['maxlen']})" for p, s, d in top))


def stage0b(rows):
    print()
    print('== 0b: 腕対 def (log((t+1)/(t_def+1))、負は速い) ==')
    by = {}
    for r in rows:
        by[(r['problem'], r['th'], r['seed'], r['cfg'])] = r
    arms = sorted({r['cfg'] for r in rows} - {'def'})
    ths = sorted({r['th'] for r in rows})
    groups = [(f'{th}T', [th]) for th in ths]
    if len(ths) > 1:
        groups.append(('合わせて', ths))
    for arm in arms:
        print(f'-- 腕 {arm}')
        for lab, tset in groups:
            xs, ns, nd, wrong, both = [], 0, 0, [], 0
            for (p, th, s, c), r in by.items():
                if c != 'def' or th not in tset:
                    continue
                a = by.get((p, th, s, arm))
                if a is None:
                    continue
                xs.append(math.log((eff_time(a) + 1) / (eff_time(r) + 1)))
                ns += solved(a)
                nd += solved(r)
                if solved(a) and solved(r):
                    both += 1
                    if abs(a['obj'] - r['obj']) > 1e-6 * max(1.0, abs(r['obj'])):
                        wrong.append(f'{p}/{th}T/s{s}')
            m, lo, hi = mean_ci(xs)
            print(f'  {lab}: 組 {len(xs)}、平均 {m:+.4f} [{lo:+.4f}, {hi:+.4f}]、比の幾何平均 {math.exp(m):.3f}、'
                  f'解けた {ns} 対 def {nd}、答えの食い違い {len(wrong)}' + (f' {wrong}' if wrong else ''))
        # 問題ごとの大きな差 (種・スレッドを合わせた平均)
        pp = defaultdict(list)
        for (p, th, s, c), r in by.items():
            if c != 'def':
                continue
            a = by.get((p, th, s, arm))
            if a is not None:
                pp[p].append(math.log((eff_time(a) + 1) / (eff_time(r) + 1)))
        lst = sorted(((sum(v) / len(v), p, len(v)) for p, v in pp.items()))
        print('  速くなった上位: ' + ', '.join(f'{p} {m:+.2f} ({n})' for m, p, n in lst[:6]))
        print('  遅くなった上位: ' + ', '.join(f'{p} {m:+.2f} ({n})' for m, p, n in lst[::-1][:6]))


def main():
    files = sys.argv[1:] or sorted(glob.glob(os.path.join(HERE, 'res_t*_s*.jsonl')))
    rows = load(files)
    print('ファイル: ' + ', '.join(f'{os.path.basename(f)}' for f in files) + f' ({len(rows)} 行)')
    stage0a(rows)
    stage0b(rows)


if __name__ == '__main__':
    main()
