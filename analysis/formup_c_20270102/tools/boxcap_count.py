"""boxcap.py の当たりを数える: python3 boxcap_count.py MPS の置き場 出力.jsonl 問題 ... (元の問題、1 問 1 プロセスで呼ぶ)"""
import json, time
from boxcap import *
M, O = sys.argv[1], sys.argv[2]
for p in sys.argv[3:]:
    L = []; m = read(f'{M}/{p}.mps.gz'); t = time.time()
    try: w = build(m, log=lambda *a: L.append(' '.join(map(str, a))))
    except Exception as e: w = None; L.append('誤り ' + repr(e))
    r = dict(p=p, det=round(time.time() - t, 2), hit=bool(w), add=[w['A'].shape[0] - m['A'].shape[0], w['A'].shape[1] - m['A'].shape[1]] if w else None, log=L[:8])
    if w and w['A'].shape[1] < 3e5: a, b = lp(m, tl=20), lp(w, tl=20); r |= dict(lp0=a[0], lp1=b[0], st=[a[1], b[1]])
    open(O, 'a').write(json.dumps(r, ensure_ascii=False) + '\n')
