"""書き出した根の LP に HiGHS の LP の前処理 (基底の戻しができる規則だけ、MIP の根と同じ形) をかけ、消えた行・列を規則ごとに数える。
使い方: python prestat.py <LP の置き場> 問題 ... → 1 問 1 行の JSON"""
import json, os, re, subprocess, sys
D = sys.argv[1]
if len(sys.argv) == 3 and sys.argv[2].startswith('@'):
    import highspy
    h = highspy.Highs(); h.setOptionValue('threads', 1); h.setOptionValue('time_limit', 200.0); h.readModel(f'{D}/{sys.argv[2][1:]}.mps')
    lp = h.getLp()
    if len(lp.integrality_): lp.integrality_ = []; h.passModel(lp)
    h.setOptionValue('presolve_rule_logging', True); h.presolve(); sys.exit()
for p in sys.argv[2:]:
    s = subprocess.run([sys.executable, __file__, D, '@' + p], capture_output=True, text=True).stdout
    g = lambda k: [int(x) for x in re.search(k + r'\s+(\d+)\s+(\d+)', s).groups()] if re.search(k + r'\s+(\d+)\s+(\d+)', s) else None
    r = {m[1].strip(): [int(m[2]), int(m[3])] for m in re.finditer(r'^([A-Z][A-Za-z\- ]+?)\s{2,}(\d+)\s+(\d+)\s+\d+\s*$', s, re.M)}
    print(json.dumps({'p': p, 'orig': g('Original  model'), 'pre': g('Presolved model'), 'nnz': (re.search(r'nonzeros (\d+)\(', s) or [0, None])[1], 'rules': {k: v for k, v in sorted(r.items(), key=lambda t: -sum(t[1])) if sum(v)}}, ensure_ascii=False), flush=True)
