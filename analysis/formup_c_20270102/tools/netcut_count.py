"""netcut.py の当たりを数える: python3 netcut_count.py MPS の置き場 出力.jsonl 問題 (HiGHS の前処理の後。1 問 1 プロセス)"""
import json
from netcut import *
M, O, p = sys.argv[1:4]
import os
if os.path.exists(O) and any(json.loads(l)['p'] == p for l in open(O)): sys.exit()
L = []; m = read(f'{M}/{p}.mps.gz'); r = dict(p=p, size=list(m['A'].shape))
try:
    m = hpre(m, 0, time_limit=20.); r['pre'] = list(m['A'].shape); w = run(m, 5, False, 40, 20, log=lambda *a: L.append(' '.join(map(str, a)))); r['info'] = w and w['info']
except Exception as e: r['err'] = repr(e)
r['log'] = L; open(O, 'a').write(json.dumps(r, ensure_ascii=False) + '\n')
