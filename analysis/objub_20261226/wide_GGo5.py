"""OBJUB の広さの計測 (GGo5) のまとめ。使い方: python3 wide_GGo5.py <raw.jsonl> <札の頭 例 r1> <文字 例 kcpnov> [T]

問題ごとに既定と札つきの時間・状態・節点、札つきの記録の OBJUB の行から
見積もりの手間 (c の estimate + p の pass + p の engine の秒)・かけ直しの数を数える。
n (ノードの伝播の打ち切り値) はログの行を出さないので「働いた」に入らない。前処理の後の見積もりの秒もログにない。
「働いた」= c の再スタート・o のやり直し・前処理のかけ直し・再スタートで目的の境界を入れた・p が列を締めた・v のどれかがある。
働かなかった問題は、節点と目的の値が既定と同じなら道筋一致として比 1 とする。
"""
import gzip, json, math, re, sys
from pathlib import Path

raw, pre, let = sys.argv[1], sys.argv[2], sys.argv[3]
T = int(sys.argv[4]) if len(sys.argv) > 4 else 1
LOG = Path(__file__).resolve().parents[1] / 'lcgol_20261224' / 'logs'
C = 1.0

def logf(tag, p):
    t4 = '_t4' if T == 4 else ''
    return LOG / f'{tag}_{p}_s1{t4}_ours.log.gz'

def scan(path):
    d = dict(est=0.0, c_rst=0, o_redo=0, pre_again=0, bounded=0, p_tight=0, v=0, lines=0)
    if not path.exists():
        d['missing'] = True
        return d
    vs = set()
    for l in gzip.open(path, 'rt', errors='replace'):
        if 'OBJUB' not in l:
            continue
        d['lines'] += 1
        if m := re.search(r'OBJUB c: estimate ([\d.]+)s', l): d['est'] += float(m[1])
        if m := re.search(r'OBJUB p pass \d+: probed \d+ of \d+ \(([\d.]+)s', l): d['est'] += float(m[1])
        if m := re.search(r'OBJUB p engine built \(([\d.]+)s', l): d['est'] += float(m[1])
        if 'OBJUB c: new solution' in l and l.rstrip().endswith('; restart'): d['c_rst'] += 1
        if 'solving again from the original problem (' in l: d['o_redo'] += 1
        if 'presolving again with the bound' in l: d['pre_again'] += 1
        if 'the objective is bounded by the solution value' in l: d['bounded'] += 1
        if m := re.search(r'OBJUB p: .*?(\d+) columns tightened', l):
            if int(m[1]) > 0: d['p_tight'] += 1
        if m := re.search(r'tightens (\d+) columns', l):
            if int(m[1]) > 0: d['p_tight'] += 1
        if 'OBJUB v:' in l: vs.add(l.strip())
    d['v'] = len(vs)
    return d

R = {}
for l in open(raw):
    r = json.loads(l)
    tag = r['tag'] if 'tag' in r else r.get('arm')
    R[(r['problem'], tag)] = r
probs = []
for (p, t) in R:
    if p not in probs: probs.append(p)
dt, kt = f'{pre}def_{T}T', f'{pre}{let}_{T}T'
rows, rat_all, rat_w = [], [], []
for p in probs:
    a, b = R.get((p, dt)), R.get((p, kt))
    if not a or not b: continue
    ra, rb = a['result'], b['result']
    s = scan(logf(kt, p))
    worked = any(s[k] for k in ('c_rst', 'o_redo', 'pre_again', 'bounded', 'p_tight', 'v'))
    same = ra.get('nodes') == rb.get('nodes') and ra.get('status') == rb.get('status') and \
        abs((ra.get('objective') or 0) - (rb.get('objective') or 0)) <= 1e-6 * max(1, abs(ra.get('objective') or 0))
    ta, tb = ra.get('time') or 300, rb.get('time') or 300
    ratio = (tb + C) / (ta + C)
    # 道筋一致 (節点・状態・値が同じ) で比 1 とするのは、節点が 1 つ以上あるときだけ。0 節点の問題は根の中の差 (n の伝播や
    # 前処理の後の見積もり) が節点に出ないので、生の比を使う
    ratio_used = 1.0 if (not worked and same and (ra.get('nodes') or 0) > 0) else ratio
    rat_all.append(math.log(ratio_used))
    if worked: rat_w.append(math.log(ratio))
    rows.append(dict(name=p, T=T, worked=worked, path_same=same, def_status=ra.get('status'), def_time=ta, def_obj=ra.get('objective'),
                     def_nodes=ra.get('nodes'), k_status=rb.get('status'), k_time=tb, k_obj=rb.get('objective'), k_nodes=rb.get('nodes'),
                     k_bound=rb.get('bound'), def_bound=ra.get('bound'), ratio=ratio, ratio_used=ratio_used, **s))
out = Path(raw).with_name(Path(raw).name.replace('_raw', '_wide'))
with open(out, 'w') as f:
    for r in rows: f.write(json.dumps(r, ensure_ascii=False) + '\n')
g = lambda xs: math.exp(sum(xs) / len(xs)) if xs else float('nan')
print(f'{len(rows)} 問、働いた {sum(r["worked"] for r in rows)} 問。幾何平均の比 (働かず道筋一致は 1): {g(rat_all):.3f}、働いた問題だけ: {g(rat_w):.3f}')
print(f'見積もりの手間の合計 {sum(r["est"] for r in rows):.1f} 秒 (既定の時間の合計 {sum(r["def_time"] for r in rows):.0f} 秒)。'
      f'c の再スタート {sum(r["c_rst"] for r in rows)}、o のやり直し {sum(r["o_redo"] for r in rows)}、前処理のかけ直し {sum(r["pre_again"] for r in rows)}、v {sum(r["v"] for r in rows)}')
print('働かず道筋が違う:', [r['name'] for r in rows if not r['worked'] and not r['path_same']])
print(f'{"問題":24s} 既定            {let:16s} 比    見積 c再 o直 前直 境 p締 v')
for r in sorted(rows, key=lambda r: -abs(math.log(r['ratio_used']))):
    if not r['worked'] and r['path_same']: continue
    print(f'{r["name"]:24s} {r["def_status"][:4]} {r["def_time"]:7.1f}  {r["k_status"][:4]} {r["k_time"]:7.1f}   {r["ratio"]:.2f}  {r["est"]:5.1f} {r["c_rst"]:3d} {r["o_redo"]:3d} {r["pre_again"]:3d} {r["bounded"]:3d} {r["p_tight"]:3d} {r["v"]:2d}'
          + ('' if r['worked'] else '  (働かず)'))
