"""lp_fuzz_wide の解き切れない種が必ず出るかを見る: python3 wrep.py 札 スレッド数 種の数 lp_fuzz_wide の種...
当方の乱数の種 (ENOMOTO_T_MIP_SEED) を 0..種の数-1 に替えて、wone.py を別のプロセスで呼ぶ。1 行 1 走の JSON"""
import json, os, subprocess, sys
tag, th, k = sys.argv[1], sys.argv[2], int(sys.argv[3]); W = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'wone.py')
base = {k_: v for k_, v in os.environ.items() if not k_.startswith('ENOMOTO_')}
for s in sys.argv[4:]:
    for sd in range(k):
        try:
            r = subprocess.run([sys.executable, W, s], env={**base, 'ENOMOTO_MIP_THREADS': th, 'ENOMOTO_T_MIP_SEED': str(sd)}, capture_output=True, text=True, cwd='/', timeout=300)
            j = [l for l in r.stdout.splitlines() if l.startswith('{')]; q = json.loads(j[-1]) if j else {'status': f'crash rc={r.returncode}', 'obj': None}
        except subprocess.TimeoutExpired: q = {'status': 'hang', 'obj': None}
        print(json.dumps({'tag': tag, 'th': int(th), 'seed': int(s), 'mipseed': sd, 'status': q['status'], 'obj': q['obj']}), flush=True)
