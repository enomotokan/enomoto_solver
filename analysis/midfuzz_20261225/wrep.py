"""lp_fuzz_wide の解き切れない種が必ず出るかを見る: python3 wrep.py 札 スレッド数 種の数 lp_fuzz_wide の種...
当方の乱数の種 (ENOMOTO_T_MIP_SEED) を 0..種の数-1 に替えて、wone.py を別のプロセスで呼ぶ。1 行 1 走の JSON
W_LOG=1 なら ENOMOTO_MIP_LOG=1 で解き、CUTFAIL_CHECK の行の数と、結論なしのときは終わりの手前の MIP: の行を 3 本残す"""
import json, os, subprocess, sys
tag, th, k = sys.argv[1], sys.argv[2], int(sys.argv[3]); W = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'wone.py')
base = {k_: v for k_, v in os.environ.items() if not k_.startswith('ENOMOTO_')}
for s in sys.argv[4:]:
    for sd in range(k):
        try:
            r = subprocess.run([sys.executable, W, s], env={**base, 'ENOMOTO_MIP_THREADS': th, 'ENOMOTO_T_MIP_SEED': str(sd), **({'ENOMOTO_MIP_LOG': '1'} if os.environ.get('W_LOG') == '1' else {})}, capture_output=True, text=True, cwd='/', timeout=300)
            j = [l for l in r.stdout.splitlines() if l.startswith('{')]; q = json.loads(j[-1]) if j else {'status': f'crash rc={r.returncode}', 'obj': None}
        except subprocess.TimeoutExpired: q = {'status': 'hang', 'obj': None}
        ex = {}
        if os.environ.get('W_LOG') == '1' and 'r' in dir():
            L = r.stderr.splitlines(); ex['cutfail'] = sum('CUTFAIL_CHECK' in l for l in L)
            ex['cutfail_lines'] = [l[:200] for l in L if 'CUTFAIL_CHECK' in l][:3]
            if q['status'] != 'optimal': ex['tail'] = [l[:200] for l in L if l.startswith('MIP:')][-3:]
        print(json.dumps({'tag': tag, 'th': int(th), 'seed': int(s), 'mipseed': sd, 'status': q['status'], 'obj': q['obj'], **ex}, ensure_ascii=False), flush=True)
