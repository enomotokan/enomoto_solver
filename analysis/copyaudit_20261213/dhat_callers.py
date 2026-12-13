"""DHAT の出力で、指定した場所 (ファイル:行、このクレートの最初の呼び出し元) の確保を、さらに上の呼び出し元ごとに分ける。
python dhat_callers.py <x.json> <ファイル:行> [深さの上限 (既定 3 段、このクレートのフレームだけ数える)]"""
import json, re, sys, collections
d = json.load(open(sys.argv[1])); site = sys.argv[2]; depth = int(sys.argv[3]) if len(sys.argv) > 3 else 3
ft = d['ftbl']; pat = re.compile(r'^0x[0-9A-F]+: (.*) \(([^()]*?):(\d+)\)$')
agg = collections.defaultdict(lambda: [0, 0])
for p in d['pps']:
    fr = []
    for i in p['fs']:
        m = pat.match(ft[i])
        if not m or m.group(2).startswith('library/') or '/' in m.group(2): continue
        if m.group(2) == 'lib.rs' and 100 <= int(m.group(3)) <= 175: continue
        fr.append(f'{m.group(2)}:{m.group(3)}')
    if not fr or fr[0] != site: continue
    k = ' <- '.join(fr[1:1 + depth])
    agg[k][0] += p['tb']; agg[k][1] += p['tbk']
for k, (tb, n) in sorted(agg.items(), key=lambda kv: -kv[1][0])[:15]:
    print(f'{tb/1e6:9.1f} MB {n:9d} 回  {k}')
