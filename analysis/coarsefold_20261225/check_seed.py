"""段 0 の子 (cf_steps/<p>.a.s0.mps) を種を変えて我々の解き手で解き、HiGHS でも解いて照合する.

使い方: python3 check_seed.py 出力.jsonl 秒 問題...  (PYTHONPATH に解き手の python を置く)
"""
import json, os, subprocess, sys, time
import highspy
D = os.path.dirname(os.path.abspath(__file__))
out, tl = sys.argv[1], float(sys.argv[2])
for p in sys.argv[3:]:
    f = f'/home/user/cf_steps/{p}.a.s0.mps'
    for seed in (0, 1, 2, 3):
        env = {k: v for k, v in os.environ.items() if not k.startswith('ENOMOTO_')}
        env.update(OPENBLAS_NUM_THREADS='1', ENOMOTO_MIP_THREADS='1', ENOMOTO_T_MIP_SEED=str(seed))
        tmp = f'/tmp/claude-0/s/181840682839/scratchpad/cs_{p}_{seed}.json'
        subprocess.run([sys.executable, D + '/steps.py', '--one', f, str(tl), tmp], env=env, capture_output=True, text=True, timeout=tl + 600, cwd='/')
        r = json.load(open(tmp)); r.pop('x', None)
        rec = dict(name=p, solver='ours', seed=seed, **r)
        print(json.dumps(rec), flush=True); open(out, 'a').write(json.dumps(rec) + '\n')
    h = highspy.Highs(); h.setOptionValue('output_flag', False); h.setOptionValue('threads', 1)
    h.setOptionValue('time_limit', tl); h.setOptionValue('mip_rel_gap', 0.0); h.setOptionValue('mip_abs_gap', 0.0)
    h.readModel(f); t = time.perf_counter(); h.run(); t = time.perf_counter() - t
    i = h.getInfo()
    rec = dict(name=p, solver='highs ' + h.version(), status=h.modelStatusToString(h.getModelStatus()), time=t,
               objective=i.objective_function_value, best_bound=i.mip_dual_bound, nodes=i.mip_node_count,
               lp=None)
    # 子の LP 値も (整数性を外して)
    g = highspy.Highs(); g.setOptionValue('output_flag', False); g.readModel(f)
    lp = g.getLp(); lp.integrality_ = []; g.passModel(lp); g.run(); rec['lp'] = g.getInfo().objective_function_value
    print(json.dumps(rec), flush=True); open(out, 'a').write(json.dumps(rec) + '\n')
