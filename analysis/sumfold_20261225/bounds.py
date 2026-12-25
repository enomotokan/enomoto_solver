"""下界を比べる (1T・直列・OPENBLAS_NUM_THREADS=1)。

python bounds.py 出力.jsonl 元の MPS の置き場 書き出しの置き場 問題の一覧
  1 問ごとに def (既定、元の問題、ノード 1 つで止める = 既定の根の全部、300 秒まで) を走り、その秒 T で of・pf (元の形・前処理の後を
  「和だけ整数」で畳んだもの、書き出しは ENOMOTO_MIP_SUMFOLD_DUMP) を T 秒まで解く。T 秒で畳んだ形の根が終わらなければ、
  根の下界のためにノード 1 つ・300 秒でもう 1 回走る (ofr・pfr)。値は最小化の形 (書き出しと同じ向き) にそろえる。
python bounds.py --one MPS 秒 ノードの上限 (0 = なし)
"""
import json, os, subprocess, sys
if sys.argv[1] == '--one':
    # スレッド数は求解の引数だけで渡す (環境変数が残ると LP の本数だけに効く、混ざった設定になる)
    TH = int(os.environ.pop('ENOMOTO_MIP_THREADS', '') or 1)
    sys.path.append(os.path.dirname(os.path.abspath(__file__)) + '/../../scripts')
    from pathlib import Path
    import time
    import run_miplib_benchmark as b
    from enomoto_solver import benchmark_highs as bh
    m = b._read_our_model_compat(bh, Path(sys.argv[2]))[0]
    sense = str(m.objective_terms()[2])
    t = time.perf_counter()
    r = m.solve(None, False, float(sys.argv[3]), None, int(sys.argv[4]) or None, TH)
    t = time.perf_counter() - t
    g = lambda k: r.get(k) if hasattr(r, 'get') else getattr(r, k, None)
    keys = ('status', 'objective', 'mip_bound', 'bound', 'best_bound', 'nodes', 'mip_nodes', 'root_bound', 'root_lp_value', 'mip_root_bound', 'mip_root_lp_value')
    print(json.dumps(dict(sense=sense, time=t, **{k: g(k) for k in keys if g(k) is not None})))
    sys.exit()
out, mb, dd, lst = sys.argv[1:5]
done = {(json.loads(l)['n'], json.loads(l)['arm']) for l in open(out)} if os.path.exists(out) else set()
env = {k: v for k, v in os.environ.items() if not k.startswith('ENOMOTO_')}
env.update(OPENBLAS_NUM_THREADS='1', ENOMOTO_MIP_THREADS='1')


def run(n, arm, f, tl, nl):
    try:
        p = subprocess.run([sys.executable, os.path.abspath(__file__), '--one', f, str(tl), str(nl)], env=env, capture_output=True, text=True, timeout=tl + 600)
        r = next((json.loads(l) for l in reversed(p.stdout.splitlines()) if l.startswith('{')), dict(status='crash', err=p.stderr[-300:]))
    except subprocess.TimeoutExpired:
        r = dict(status='hang')
    r = dict(n=n, arm=arm, tl=tl, **r)
    with open(out, 'a') as h: h.write(json.dumps(r) + '\n')
    return r


for n in open(lst).read().split():
    if (n, 'end') in done: continue
    d = run(n, 'def', f'{mb}/{n}.mps.gz', 300, 1); T = d.get('time') or 300; best = -float('inf')
    for arm in ('of', 'pf'):
        f = f'{dd}/{n}.{arm}.mps'
        if not os.path.exists(f): continue
        r = run(n, arm, f, min(max(T, 0.05), 300), 0)
        best = max(best, float('inf') if r.get('status') == 'infeasible' else r['best_bound'] if r.get('best_bound') is not None else best)
        if r.get('status') == 'time_limit' and not (r.get('nodes') or 0) > 1: run(n, arm + 'r', f, 300, 1)
    # 対照: 畳んだ形が上回ったら、既定も同じ秒だけノードの制限なしで解く (畳みの得と探索の得を分ける)
    b = d.get('best_bound'); b = -float('inf') if b is None else -b if 'max' in d.get('sense', '') else b
    if d.get('status') != 'optimal' and best > b + 1e-6 * (1 + abs(b) if abs(b) < 1e300 else 1): run(n, 'dt', f'{mb}/{n}.mps.gz', min(max(T, 0.05), 300), 0)
    with open(out, 'a') as h: h.write(json.dumps(dict(n=n, arm='end')) + '\n')
