"""書き出した根の LP (MPS、整数性は外して読む) を当方の LP の経路 (LP の前処理つき、1 スレッド) で解く。
使い方: python lpours.py <LP の MPS> <秒> <simplex|ipm_crossover|interior|auto>。最後の行に JSON。"""
import json, sys, time
sys.path.insert(0, 'scripts')
from pathlib import Path
import run_miplib_benchmark as rb
from enomoto_solver import benchmark_highs as bh
m = rb._read_our_model_compat(bh, Path(sys.argv[1]))[0]
t = time.time(); r = m.solve(sys.argv[3], False, float(sys.argv[2]), None, None, 1)
print(json.dumps({'status': r['status'], 'obj': r['objective'], 'secs': round(time.time() - t, 2), 'iters': r.get('lp_iterations')}))
