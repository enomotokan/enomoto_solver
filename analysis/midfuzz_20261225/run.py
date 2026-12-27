"""中くらいの乱数の MIP で、我々の答えを HiGHS (ギャップ 0) と比べる。

python3 run.py 出力.jsonl 真の値.jsonl スレッド 種 秒 MPS...
  真の値: HiGHS 1T・ギャップ 0・秒の上限 (同じ「秒」) で解き、解を整数に丸めて元の行で確かめた値。真の値.jsonl に貯めて使い回す。
  我々: 子プロセスで解く (ENOMOTO_MIP_THREADS=スレッド、ENOMOTO_T_MIP_SEED=種)。解も元の行で確かめる。
  MF_LOG=1 なら ENOMOTO_MIP_LOG=1 で解き、再スタート・ORBHIDE・MERGEMAP・orbitope の行の数を log に書く。
  判定 (HiGHS が最適まで解けた問題だけ):
    worse   我々が最適と言った値が真の値より悪い
    infeas  実行不能の食い違い (どちらかだけが実行不能)
    bound   我々の下界が真の値を越えた (時間切れでも)
    solviol 我々の解が元の行を破る
python3 run.py --one MPS 秒 スレッド 出力.json   (子プロセスの中身)
"""
import json, os, re, subprocess, sys, time
import numpy as np
from judge import check  # 解の行の破れ
HERE = os.path.dirname(os.path.abspath(__file__))
TOL = 1e-6
# 機能が実際に働いたかの目印 (ENOMOTO_MIP_LOG=1 の行)。値は当たった行の数
FEAT = dict(
    restart=r'MIP: restart \d+ \(',
    newfix=r'MIP: restart \d+ \([1-9]\d* of',                      # 再スタートで根の固定が新たに入った
    drop=r'RESTART_DROP_FIXED: columns',                              # 再スタートで列が消えた
    lcgcarry=r'literal conflicts carried to the restart: [1-9]|learned conflicts carried|of \d+ literal conflicts from before the restart added',
    cutcarry=r'[1-9]\d* cuts from before the restart (put in the cut pool|added back)',
    merge=r'MERGEMAP:|merged \d+ parallel rows|twins as orbitopes',
    submip=r'MIP:   sub-MIP: ',                                       # 副 MIP が走った回数 (SUBA_STOP=en の検査、Gkoa 12-27)
    comp=r'COMPSPLIT: [2-9]\d* components|COMPSPLIT: \d\d+ components|solving it separately',
    sym=r'MIP: symmetry: \d+ generators',
    orbitope=r'full orbitopes|ORBGRP: [1-9]',
    orbfix=r'orbital fixing \(\d+ generators\): fixed [1-9]|MIP: orbitopes \d+: fixed [1-9]',
    symrestart=r'HO6_SYMRESTART|orbital fixing after the restart keeps|ORBHIDE',
    tpre=r'TPRE: keeping the solution',
    tjit=r'MIP_TJIT: on',
    objub=r'MIP: OBJUB: restart \d+: the objective',             # ENOMOTO_MIP_OBJUB: 解の値で目的の列を縛って前処理をかけ直した
    objubc=r'MIP: OBJUB c: new solution .*; restart',                  # OBJUB の c: 解が良くなって再スタート
    objubm=r'MIP: OBJUB m: [1-9]',                                       # OBJUB の m: 目的の行を前処理の間だけ持った
    objubp=r'MIP: OBJUB p: the solution value \S+ tightens [1-9]',           # OBJUB の p: 打ち切り値つきのプロービングで境界が締まった
    objubpr=r'MIP: OBJUB p: restart',                                   # OBJUB の p で再スタート
    objubo=r'MIP: OBJUB o: solving again from the original problem',  # OBJUB の o: 元の問題からやり直した
    objubk=r'MIP: OBJUB: solution \S+ after the presolve',            # OBJUB の k: 前処理の後に解の値で縮みを見積もった
    objcol=r'MIP: OBJUB: column \d+ ',                                 # OBJUB が目的の列を見つけた
    implb=r'IMPLBTOL: n \d+ new [1-9]',                                # IMPLBTOL で整数と分かる列が増えた (ENOMOTO_MIP_IMPLBTOL_LOG=1)
    dwbs=r'MIP: DWBOUND start: \d+ blocks',                              # DWBOUND: 塊を見つけて列生成を始めた
    dwlb=r'MIP: DWBOUND: lower bound',                                  # DWBOUND: 下界を返した
    dwsol=r'MIP: DWBOUND: solution offered: accepted true',             # DWBOUND: 解を渡して受け入れられた
    dwpr=r'MIP: DWBOUND: the column generation proves',                 # DWBOUND: 列生成で (より良い) 解が無いと示した
    dwturn=r'MIP: DWBOUND turn \d+:',                                    # DWBOUND: 1T で列生成の番が回った
    dwrole=r'MIP: DWBOUND role (?!rests)',                              # DWBOUND: 4T で従が役を終えた
    dwrest=r'MIP: DWBOUND role rests',                                  # DWBOUND e: 4T で役が一時木に戻った
    dstk=r'MIP: DUALSTACK: LP ',                                        # DUALSTACK を使った
    acfx=r'interior rounding: ENOMOTO_MIP_HO4_ACFIX=d: LP bounds',      # HO4_ACFIX=d で固定を試した
    errens=r'MIP: ERRENS: the sub-MIP heuristics before the early restart improved', # ERRENS で解が良くなった
    errens0=r'MIP: ERRENS: the sub-MIP heuristics',                     # ERRENS を通った
    substop=r'SUBSTOP: stopping a root sub-MIP',                        # SUBSTOP で根の sub-MIP を止めた
    dropc=r'MIP: DROPFIXED_CARRY: ',                                    # DROPFIXED_CARRY で固定列を落とした
    pba=r'MIP: POOLBACK a: round \d+: \d+ pool cuts, obj',             # POOLBACK a: プールのカットが LP に残って働いた
    pbarm=r'MIP: POOLBACK a: round \d+: LP with \d+ pool cuts ended',  # POOLBACK a: 足して戻した回
    pbr=r'MIP: POOLBACK r: round \d+: \d+ violated pool cuts put first', # POOLBACK r: 破られたカットを先に入れた
    tpa=r'MIP: TICKPAR waits a [1-9]',            # TICKPAR の a: 並列プロービングで別スレッドを待った手間が 0 でない
    tpb=r'MIP: TICKPAR waits a \S+ b [1-9]',      # TICKPAR の b: 先回りの強分枝で待った手間が 0 でない
    tpc=r'MIP: TICKPAR waits a \S+ b \S+ c [1-9]', # TICKPAR の c: 根の分離の並列で待った手間が 0 でない
    symcut=r'MIP: symmetry: SYMCUT: restart', # SYMCUT: 再スタートで生成元を確かめ直した
    symcutp=r'SYMCUT: restart \d+: (\d+) generators hold in the rows, (?!\1 with)\d+ with', # SYMCUT: カットを除けば残る生成元が増えた
    symfixw=r'MIP: SYMFIXW: restart \d+: [1-9]\d* bounds copied', # SYMFIXW: 軌道で写した締めが 1 個以上
    symkeepall=r'orbital fixing after the restart keeps (\d+) of \1 generators', # 再スタート後も生成元が全部残った
)


def highs(f, tl):
    import highspy
    h = highspy.Highs(); h.setOptionValue('output_flag', False); h.setOptionValue('threads', 1)
    h.setOptionValue('time_limit', tl); h.setOptionValue('mip_rel_gap', 0.0); h.setOptionValue('mip_abs_gap', 0.0)
    h.readModel(f); t = time.perf_counter(); h.run(); t = time.perf_counter() - t
    st = h.modelStatusToString(h.getModelStatus()); i = h.getInfo(); lp = h.getLp()
    r = dict(status=st, time=t, objective=i.objective_function_value, bound=i.mip_dual_bound, nodes=i.mip_node_count, version=h.version(),
             sense=-1 if lp.sense_ == highspy.ObjSense.kMaximize else 1)
    if st == 'Optimal':
        x = np.array(h.getSolution().col_value); it = [j for j, q in enumerate(lp.integrality_) if int(q) == 1]
        x[it] = np.round(x[it]); v, o = check(lp, x)
        r.update(viol=v, true=o if v < 1e-6 else None)  # 丸めて行を破るなら真の値にしない
    return r


if sys.argv[1] == '--one':
    sys.path.append(HERE + '/../../scripts')
    from pathlib import Path
    import run_miplib_benchmark as b
    from enomoto_solver import benchmark_highs as bh
    f, tl, th, o = sys.argv[2], float(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
    m = b._read_our_model_compat(bh, Path(f))[0]
    t = time.perf_counter(); r = m.solve(None, False, tl, None, None, th); t = time.perf_counter() - t
    g = lambda k: r.get(k) if hasattr(r, 'get') else getattr(r, k, None)
    x = g('x')
    json.dump(dict(status=g('status'), time=t, objective=g('objective'), bound=g('best_bound'), nodes=g('nodes'),
                   x=None if x is None else [float(v) for v in x]), open(o, 'w'))
    sys.exit()

out, tru, th, seed, tl = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], float(sys.argv[5])
T = {r['name']: r for r in map(json.loads, open(tru))} if os.path.exists(tru) else {}
done = {(r['name'], r['th'], r['seed']) for r in map(json.loads, open(out))} if os.path.exists(out) else set()
import highspy
from judge import judge  # MF_TRUE_EXTRA の表もここで読む
for f in sys.argv[6:]:
    n = os.path.basename(f).rsplit('.mps', 1)[0]
    if (n, th, seed) in done: continue
    if n not in T:
        T[n] = dict(name=n, **highs(f, tl)); open(tru, 'a').write(json.dumps(T[n]) + '\n')
    h = T[n]
    env = {k: v for k, v in os.environ.items() if not k.startswith('ENOMOTO_')}
    env.update(OPENBLAS_NUM_THREADS='1', ENOMOTO_MIP_THREADS=th, ENOMOTO_T_MIP_SEED=seed)
    for kv in os.environ.get('MF_ENV', '').split():  # 子に渡す ENOMOTO_ 変数 (例 MF_ENV="ENOMOTO_MIP_ORBROWS_CHECK=1")
        k, v = kv.split('=', 1); env[k] = v
    if os.environ.get('MF_LOG') == '1': env['ENOMOTO_MIP_LOG'] = '1'  # 再スタート・ORBHIDE・MERGEMAP を通ったかを数える
    tmp = os.path.join(os.environ.get('MF_TMPDIR', '/tmp/claude-0/s/181840682839/scratchpad'), f'mf_{os.getpid()}.json')  # MF_TMPDIR で置き場を変える (Gkoa 12-27)
    if os.path.exists(tmp): os.remove(tmp)
    try:
        p = subprocess.run([sys.executable, __file__, '--one', f, str(tl), th, tmp], env=env, capture_output=True, text=True, timeout=tl + 300, cwd='/')
        r = json.load(open(tmp)); r['exit'] = p.returncode
        if os.environ.get('MF_LOG') == '1':
            L = (p.stderr or '') + (p.stdout or '')
            r['log'] = {k: L.count(k) for k in ('MIP: restart check', 'ORBHIDE:', 'MERGEMAP:', 'orbitope', 'MIP_ORBROWS_CHECK: BAD')}
            if os.environ.get('MF_KEEPLOG'): open(f"{os.environ['MF_KEEPLOG']}/{n}_{th}_{seed}.log", 'w').write(L)
            r['feat'] = {k: len(re.findall(p, L)) for k, p in FEAT.items()}
            ck = [l for l in L.splitlines() if 'MIP_ORBROWS_CHECK:' in l and 'checked' in l]
            if ck: r['orbrows'] = ck[-1].strip()[:200]
    except Exception as e:
        r = dict(status='crash', err=repr(e)[:300])
    x = r.pop('x', None); bad = []
    rd = highspy.Highs(); rd.setOptionValue('output_flag', False); rd.readModel(f); lp = rd.getLp()
    if x is not None and r.get('status') in ('optimal', 'time_limit', 'node_limit'):
        v, o = check(lp, x); r['viol'] = v
        if v > 1e-5: bad.append('solviol')
    tv, known, jb = judge(n, h, r); bad += jb
    rec = dict(name=n, th=th, seed=seed, tl=tl, highs=h['status'], true=tv, known=known, bad=bad, **r)
    open(out, 'a').write(json.dumps(rec) + '\n')
    print(n, th, seed, h['status'], f"{h['time']:.1f}s", tv, '|', r.get('status'), r.get('objective'), r.get('bound'), r.get('nodes'), f"{r.get('time', 0):.1f}s", bad or '', flush=True)
