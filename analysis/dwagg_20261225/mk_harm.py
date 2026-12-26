"""見ていない問題での害の計測の仕事の表を作る。
scan240.jsonl でブロックの見つかった問題から、作りながら見た 5 問を除いた全部。
既定 (DWBOUND=0) と試作 (1vhc) を問題ごとに交互に、1T を先に、続けて 4T。300 秒、種 1。"""
import json, os
H = os.path.dirname(os.path.abspath(__file__))
SEEN = {'brazil3', 'cvs16r128-89', 'wolgan', 'noswot', 'neos-911970'}
F = [r['problem'] for r in map(json.loads, open(f'{H}/scan240.jsonl')) if r.get('found')]
FAST = ['mcsched', 'neos-3402294-bobin', 'neos-3627168-kasai']  # 既定の 1T が 300 秒以内に解く
P = FAST + [p for p in F if p not in FAST and not any(s in p for s in SEEN)]
J = [[p, 1, 300, t, k, {'ENOMOTO_MIP_DWBOUND': v}]
     for t in (1, 4) for p in P for k, v in (('def', '0'), ('hc', '1vhc'))]
json.dump(J, open(f'{H}/jobs_harm.json', 'w'), indent=0)
print(len(P), len(J))
