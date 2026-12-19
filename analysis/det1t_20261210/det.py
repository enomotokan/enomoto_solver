"""1T の決定性の確かめ (HEAD5 の依頼、2026-12-10): python3 det.py 問題の一覧 回数 秒 出力
ENOMOTO_* を外して ENOMOTO_MIP_THREADS=1・ENOMOTO_MIP_LOG=1 で、各問題を続けて「回数」回解き、状態・目的値・ノード数・最後の経過の行の数え
(lp_iters・sb_iters・node_iters・heur_iters・dive_iters) を 1 行ずつ出力 (jsonl) に足す。同じ (問題, 回) は飛ばす"""
import json, os, re, subprocess, sys, time
from pathlib import Path
WT = Path(__file__).resolve().parents[2]
probs = [l.strip() for l in open(sys.argv[1]) if l.strip()]
reps, tl, out = int(sys.argv[2]), sys.argv[3], Path(sys.argv[4])
done = set()
if out.exists():
    for l in open(out):
        r = json.loads(l); done.add((r['problem'], r['rep']))
env = {k: v for k, v in os.environ.items() if not k.startswith('ENOMOTO_')}
env.update(ENOMOTO_MIP_THREADS='1', ENOMOTO_MIP_LOG='1')
for p in probs:
    for k in range(reps):
        if (p, k) in done: continue
        t0 = time.time()
        r = subprocess.run([sys.executable, str(WT / 'scripts/run_miplib_benchmark.py'), '--worker-ours', str(WT / '.miplib_cache' / f'{p}.mps'), '--time-limit', tl, '--threads', '1'], cwd=WT, env=env, capture_output=True, text=True)
        try: res = json.loads(r.stdout.strip().splitlines()[-1])
        except Exception: res = {'status': 'crash', 'rc': r.returncode}
        last = [l for l in r.stderr.splitlines() if re.search(r' nodes +\d+ open', l)]
        cnt = {}
        if last:
            for key in ('nodes', 'lp_iters', 'sb_iters', 'node_iters', 'heur_iters', 'dive_iters'):
                m = re.search(key + r' +(\d+)', last[-1]); cnt[key] = int(m.group(1)) if m else None
        row = dict(problem=p, rep=k, status=res.get('status'), obj=res.get('objective'), bound=res.get('bound'), nodes=res.get('nodes'), time=res.get('time'), last=cnt, wall=round(time.time() - t0, 1))
        with open(out, 'a') as f: f.write(json.dumps(row) + '\n')
        print(p, k, row['status'], row['obj'], row['nodes'], cnt.get('lp_iters'), flush=True)
