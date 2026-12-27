"""lp_fuzz_wide の誤答の種で、既存の札を 1 つずつ切って正答に戻るかを見る (外れる段の見当): python3 wstage.py 正しい値の表.json スレッド数
解き手は札を一度読んで覚えるので、1 回ごとに wone.py を別のプロセスで呼ぶ。
表は {種: 正しい値} (wclass.py の緩め 0 で実行可能な HiGHS の組の値)。正答は相対 1e-6 で合うこと。"""
import json, os, sys
FLAGS = [('既定', {}), ('NO_PRESOLVE', {'ENOMOTO_MIP_NO_PRESOLVE': '1'}), ('NO_RESTART', {'ENOMOTO_MIP_NO_RESTART': '1'}),
         ('ROOTLCG=0', {'ENOMOTO_MIP_ROOTLCG': '0'}), ('NO_CUTS', {'ENOMOTO_MIP_NO_CUTS': '1'}), ('LCG_LEAF_OPEN=0', {'ENOMOTO_T_LCG_LEAF_OPEN': '0'})]
import subprocess
# 第 3 引数 pol: 前処理なしの解き直しで元の問題を破る暫定解が通る種 (9046570・9064360) の切り分け
if len(sys.argv) > 3 and sys.argv[3] == 'pol':
    FLAGS = [('既定', {}), ('POLISH_ROOT=0', {'ENOMOTO_MIP_POLISH_ROOT': '0'}), ('NO_RESTART', {'ENOMOTO_MIP_NO_RESTART': '1'}), ('FJ=0', {'ENOMOTO_MIP_FJ': '0'}),
             ('ROOTLCG=0', {'ENOMOTO_MIP_ROOTLCG': '0'}), ('ROUND_ERR=0', {'ENOMOTO_T_MIP_ROUND_ERR': '0'}), ('FEASABS=0', {'ENOMOTO_T_MIP_FEASABS': '0'}), ('RISE_RESOLVE=0', {'ENOMOTO_T_MIP_RISE_RESOLVE': '0'})]
# 第 3 引数 guard: 0.3.6 の後 (2026-12-24) に入った返す直前の守り BESTGUARD と、磨きで値が上がったときの解き直し RISE_RESOLVE を切る
if len(sys.argv) > 3 and sys.argv[3] == 'guard':
    FLAGS = [('既定', {}), ('BESTGUARD=0', {'ENOMOTO_T_MIP_BESTGUARD': '0'}), ('RISE_RESOLVE=0', {'ENOMOTO_T_MIP_RISE_RESOLVE': '0'}),
             ('両方 0', {'ENOMOTO_T_MIP_BESTGUARD': '0', 'ENOMOTO_T_MIP_RISE_RESOLVE': '0'}), ('NO_PRESOLVE', {'ENOMOTO_MIP_NO_PRESOLVE': '1'})]
# 第 3 引数 fix: 今日の広い係数の誤答の直し (札で前の動きに戻せるもの) を 1 つずつ切る
if len(sys.argv) > 3 and sys.argv[3] == 'fix':
    FLAGS = [('既定', {}), ('NO_PRESOLVE', {'ENOMOTO_MIP_NO_PRESOLVE': '1'}), ('UNITROW_SWAP=0', {'ENOMOTO_T_UNITROW_SWAP': '0'}), ('ROWERR_AMPL=0', {'ENOMOTO_T_ROWERR_AMPL': '0'}),
             ('ROWERR_LOGIC=0', {'ENOMOTO_T_ROWERR_LOGIC': '0'}), ('LCG_LEAF_OPEN=0', {'ENOMOTO_T_LCG_LEAF_OPEN': '0'}), ('TINYCOEF=0', {'ENOMOTO_TINYCOEF': '0'}), ('FINALCHECK=0', {'ENOMOTO_MIP_FINALCHECK': '0'})]
T = json.load(open(sys.argv[1])); TH = sys.argv[2]; W = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'wone.py')
base = {k: v for k, v in os.environ.items() if not k.startswith('ENOMOTO_')}
for s, z in T.items():
    row = {'seed': int(s), 'true': z}
    for nm, e in FLAGS:
        r = subprocess.run([sys.executable, W, s], env={**base, 'ENOMOTO_MIP_THREADS': TH, **e}, capture_output=True, text=True, cwd='/', timeout=300)
        j = [l for l in r.stdout.splitlines() if l.startswith('{')]
        if not j: row[nm] = f'crash rc={r.returncode}'; continue
        q = json.loads(j[-1]); st, ob = q['status'], q['obj']
        row[nm] = f'{st} {ob}' + (' 正' if st == 'optimal' and abs(ob - z) <= 1e-6 * (1 + abs(z)) else '')
    print(json.dumps(row, ensure_ascii=False), flush=True)
