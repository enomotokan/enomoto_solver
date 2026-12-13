"""DHAT の出力 (heap か copy) を、このクレートの最初の呼び出し元 (ファイル:行) ごとに集める。
python dhat_top.py <x.json> [上位の数] [--fn]  (--fn は関数ごと)。tb = 総バイト、tbk = 回数 (copy の回数)。"""
import json, re, sys, collections, os
SRC = set()
for r, _, fs in os.walk('/home/user/enomoto_solver/src'):
    SRC.update(f for f in fs if f.endswith('.rs'))
d = json.load(open(sys.argv[1]))
N = int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].isdigit() else 40
BYFN = '--fn' in sys.argv
ft = d['ftbl']
pat = re.compile(r'^0x[0-9A-F]+: (.*) \(([^()]*?):(\d+)\)$')
def ours(i):
    m = pat.match(ft[i])
    if not m: return None
    fn, f, ln = m.groups()
    if f.startswith('library/') or '/' in f or f not in SRC: return None
    if f == 'lib.rs' and 100 <= int(ln) <= 175: return None  # 割り当て器の包み
    return fn, f, int(ln)
agg = collections.defaultdict(lambda: [0, 0, None])
tot = [0, 0]
for p in d['pps']:
    key = None
    for i in p['fs']:
        o = ours(i)
        if o:
            if BYFN:
                # 関数名 (_core:: を含む最初のフレーム) で束ねる
                for j in p['fs'][p['fs'].index(i):]:
                    m = pat.match(ft[j])
                    if m and '_core::' in m.group(1):
                        key = re.sub(r'::\{closure#\d+\}', '', m.group(1)); break
            else:
                key = f'{o[1]}:{o[2]}'
                if agg[key][2] is None: agg[key][2] = o[0]
            break
    if key is None: key = '(外)'
    agg[key][0] += p['tb']; agg[key][1] += p['tbk']
    tot[0] += p['tb']; tot[1] += p['tbk']
print(f"# {sys.argv[1]} mode={d.get('mode')} 総 {tot[0]/1e6:.1f} MB / {tot[1]} 回")
for k, (tb, tbk, fn) in sorted(agg.items(), key=lambda kv: -kv[1][0])[:N]:
    print(f"{tb/1e6:10.1f} MB {100*tb/max(1,tot[0]):5.1f}% {tbk:10d} 回  {k}  {fn or ''}"[:220])
