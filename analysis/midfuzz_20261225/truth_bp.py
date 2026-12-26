"""箱詰めの型 (bp・bp2・bpc・bpi) の真の値を、PACKALNS の全探索 bpx (analysis/packalns_20261225/bpx.rs) で決める。
gen.py で同じ種から作り直し、M.bp の成分 (大きさ, 容量) ごとに bpx に渡して箱の数を足す。bpi は需要の数だけ大きさを並べたもの。

python3 truth_bp.py bpx の置き場 表.json 秒 名前... (名前は bpc_3 など。表は {名前: 値}、すでにある名前は飛ばす)
"""
import json, os, random, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen import T
bpx, out, tl = sys.argv[1], sys.argv[2], sys.argv[3]
D = json.load(open(out)) if os.path.exists(out) else {}
for n in sys.argv[4:]:
    if n in D: continue
    t, s = n.rsplit('_', 1); m = T[t](random.Random(f'{t}{s}'), 1)
    if not m.bp: print(n, '箱詰めの成分なし'); continue
    tot = 0
    for sz, cap in m.bp:
        if len(sz) > 64: tot = None; print(n, '品目が 64 個を越える', len(sz)); break
        p = subprocess.run([bpx], input=' '.join(map(str, [cap, tl] + list(sz))), capture_output=True, text=True)
        k = [int(x) for x in re.findall(r'K=(\d+) 入る \(検算済み\)', p.stdout)]
        if not k: tot = None; print(n, '決まらない', p.stdout.strip().splitlines()[-1:] if p.stdout else p.stderr[-200:]); break
        tot += k[0]
    if tot is None: continue
    D[n] = float(tot); json.dump(D, open(out, 'w'), indent=0); print(n, len(m.bp), '成分', tot, flush=True)
