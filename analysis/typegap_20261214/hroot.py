# HiGHS 1.16.1 の根 (mip_max_nodes = 1) の下界を、手法を切った形で測る (型ごとの手法の裏取り)。
# 使い方 (リポジトリの根から): PYTHONPATH=<highspy 1.16.1> python3 analysis/typegap_20261214/hroot.py 問題 形,形,... [秒]
# 形: base、norestart (mip_allow_restart=off)、noheur (mip_heuristic_effort=0)、nosym (mip_detect_symmetry=off)、
#     nofj (mip_heuristic_run_feasibility_jump=off)、noheurall (発見的解法の手間 0 と FJ 切)、noheurall_norestart (それに再スタート切)、
#     noprobe (presolve_rule_off の Probing)、noenum (Enumeration)、nopre (presolve=off)、noprobenum (Probing と Enumeration)
import highspy, sys, time
p = sys.argv[1]; specs = sys.argv[2].split(','); tl = float(sys.argv[3]) if len(sys.argv) > 3 else 300.0
OPT = {'base': {}, 'norestart': {'mip_allow_restart': False}, 'noheur': {'mip_heuristic_effort': 0.0},
       'nosym': {'mip_detect_symmetry': False}, 'noprobe': {'presolve_rule_off': 1 << 15}, 'noenum': {'presolve_rule_off': 1 << 16},
       'noprobenum': {'presolve_rule_off': (1 << 15) | (1 << 16)}, 'nopre': {'presolve': 'off'},
       'nofj': {'mip_heuristic_run_feasibility_jump': False}, 'noheurall': {'mip_heuristic_effort': 0.0, 'mip_heuristic_run_feasibility_jump': False},
       'noheurall_norestart': {'mip_heuristic_effort': 0.0, 'mip_heuristic_run_feasibility_jump': False, 'mip_allow_restart': False}}
for s in specs:
    h = highspy.Highs(); h.setOptionValue('output_flag', False); h.setOptionValue('threads', 1); h.setOptionValue('random_seed', 1)
    h.setOptionValue('mip_max_nodes', 1); h.setOptionValue('time_limit', tl)
    for k, v in OPT[s].items(): h.setOptionValue(k, v)
    h.readModel(f'.miplib_cache/{p}.mps'); t = time.time(); h.run(); info = h.getInfo()
    print(p, s, 'dual', round(info.mip_dual_bound, 6), 'primal', round(info.objective_function_value, 6) if info.primal_solution_status else None,
          'status', h.modelStatusToString(h.getModelStatus()), 'nodes', info.mip_node_count, 'secs', round(time.time() - t, 1), flush=True)
