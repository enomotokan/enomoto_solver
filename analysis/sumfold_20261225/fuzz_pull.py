"""P6 (子の根のカットを元の問題に戻す) の正しさを、対称な乱数の小さな MIP で確かめる: 戻した行を足しても最適値が変わらない、戻した後の LP の値 >= 子の値。

python fuzz_pull.py 戻した行のある問題の数 [開始の種] [own]     (PYTHONPATH は .map を書く版の enomoto_solver)
作り方: 係数がばらばらの小さな問題の写し 2〜4 個を共通の行でつなぐ (畳んでも列が残り、子のカットが働く)。1 割は fuzz_sumside.py のもの。元の形 (.o/.of) と前処理の後 (.p/.pf) の両方。子の設定は timeline.py の ND と平行列の併合なし。
"""
import glob, json, os, random, subprocess, sys, tempfile
import numpy as np, highspy
N = int(sys.argv[1]); seed = int(sys.argv[2]) if len(sys.argv) > 2 else 0
OWN = 'own' in sys.argv  # 子の暫定解を打ち切り値に使う (誤った行が戻りうる)。対照用
A = os.path.dirname(os.path.abspath(__file__)); sys.argv = ['x']
sys.path.insert(0, A)
from timeline import ND
exec(open(A + '/../drcr_20261110/fuzz_fold.py').read().split('\nN = int(sys.argv[1])')[0].replace('__file__', repr(A + '/../drcr_20261110/fuzz_fold.py')))
s = open(A + '/fuzz_sumside.py').read(); exec(s[s.index('def binpack'):s.index('tmp = tempfile')])
env0 = {k: v for k, v in os.environ.items() if not k.startswith('ENOMOTO_')}; env0['OPENBLAS_NUM_THREADS'] = '1'


def blocks(g):
    n = g.randint(5, 9); t = g.randint(2, 4); u = [g.choice([1, 1, 1, 2, 5]) for _ in range(n)]; it = [g.random() < 0.9 for _ in range(n)]
    lo = [0.0] * (n * t); up = [float(v) for _ in range(t) for v in u]; sg = g.choice([1, -1])
    c = [sg * float(v) for v in [g.randint(5, 40) for _ in range(n)]] * t; rows, rlo, rup = [], [], []
    def add(r, w, f, pk):
        # sg = 1 (最小化) は覆い、-1 は詰め込み。ときどき符号をまぜる
        cap = f * sum(a * u[j] for j, a in r) * w; cap = round(cap) + g.choice([0, 0, 0.5])
        for k in pk: rows.append([(q * n + j, float(a)) for q in k for j, a in r]); rlo.append(cap if sg > 0 else -inf); rup.append(inf if sg > 0 else cap)
    for _ in range(g.randint(1, 3)): add([(j, g.randint(3, 45)) for j in range(n) if g.random() < 0.8] or [(0, 1)], 1, g.uniform(0.3, 0.7), [[k] for k in range(t)])
    for _ in range(g.randint(1, 3)): add([(j, g.randint(3, 45)) for j in range(n) if g.random() < 0.7] or [(0, 1)], t, g.uniform(0.3, 0.7), [list(range(t))])
    it = it * t
    if g.random() < 0.6:
        # 写しごとに、消せる列 (等式で決まる連続列・スラック・平行な列) を足す
        w = [(j, float(g.randint(1, 9))) for j in g.sample(range(n), min(3, n))]; kc = float(g.randint(1, 5)); fr = g.random() < 0.5; par = g.random() < 0.5; cc = sg * g.randint(1, 6); jp = g.randrange(n)
        for k in range(t):
            y = len(lo); lo.append(0.0); up.append(inf if fr else sum(a * u[j] for j, a in w)); c.append(float(cc)); it.append(False)
            rows.append([(k * n + j, a) for j, a in w] + [(y, -kc)]); rlo.append(0.0); rup.append(0.0)
            rows[0 + k].append((y, 1.0 if sg > 0 else 2.0))
            if par:
                z = len(lo); lo.append(0.0); up.append(3.0); c.append(c[k * n + jp]); it.append(True)
                for r in rows:
                    a = dict(r).get(k * n + jp)
                    if a: r.append((z, a))
    return lo, up, c, it, rows, rlo, rup


def mip(f):
    h = highspy.Highs(); h.setOptionValue('output_flag', False); h.setOptionValue('threads', 1); h.setOptionValue('mip_rel_gap', 0.0); h.setOptionValue('time_limit', 60.0); h.readModel(f); h.run()
    return h.modelStatusToString(h.getModelStatus()), h.getInfo().objective_function_value


def write(lp, f):
    lo, up, c, it, rows, rlo, rup = lp; h = highspy.Highs(); h.setOptionValue('output_flag', False)
    for j in range(len(lo)):
        h.addCol(c[j], lo[j], up[j], 0, np.array([], dtype=np.int32), np.array([]))
        if it[j]: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for r, a, b in zip(rows, rlo, rup):
        d = {}
        for j, v in r: d[j] = d.get(j, 0.0) + v
        h.addRow(a, b, len(d), np.array(list(d), dtype=np.int32), np.array(list(d.values())))
    h.writeModel(f)


def one(f, t, nodes, env): return subprocess.run([sys.executable, '-B', A + '/bounds.py', '--one', f, str(t), str(nodes)], env={**env0, **env}, capture_output=True, text=True)


TR = dict.fromkeys(['問題', '行', '緩めた', '捨てた', 'S', 'P', 'N'], 0)
ran = bad = tried = rows = gain = err = 0; kinds = {}
while ran < N:
    g = random.Random(seed * 7919 + 13); t = g.random(); tried += 1; lp = blocks(g) if t < 0.9 else binpack(g) if t < 0.95 else color(g); seed += 1
    with tempfile.TemporaryDirectory() as d:
        write(lp, d + '/a.mps'); one(d + '/a.mps', 20, 1, {'ENOMOTO_MIP_SUMFOLD_DUMP': d + '/x'})
        for b in 'op':
            if not os.path.exists(f'{d}/x.{b}f.map'): continue
            c = f'{d}/{b}'; os.mkdir(c)
            one(f'{d}/x.{b}f.mps', 20, 1, {**ND, **({} if OWN else {'ENOMOTO_MIP_DEBUG_NO_OWN_CUTOFF': '1', 'ENOMOTO_MIP_COMPSPLIT': '0', 'ENOMOTO_MIP_RESTART_DROP_FIXED': '0'}), 'ENOMOTO_DISABLE_PARALLELCOLS': '1', 'ENOMOTO_MIP_FOLD': '0', 'ENOMOTO_MIP_DEBUG_DUMP_CUT_LP': c})
            l = sorted(glob.glob(c + '/*Optimal.mps'), key=os.path.getmtime)
            if not l: continue
            r = subprocess.run([sys.executable, '-B', A + '/pullback.py', f'{d}/x.{b}.mps', f'{d}/x.{b}f.mps', f'{d}/x.{b}f.map', l[-1], c + '/out.mps'], capture_output=True, text=True)
            if r.returncode: err += 1; print('ERR 種', seed - 1, b, r.stderr[-200:], flush=True); continue
            j = json.loads(r.stdout.splitlines()[-1])
            if not j['pull_rows']: continue
            ran += 1; rows += j['pull_rows']; kinds[b] = kinds.get(b, 0) + 1; gain += j['orig_plus'][0] > j['orig_lp'][0] + 1e-6
            u, v = mip(f'{d}/x.{b}.mps'), mip(c + '/out.mps')
            if u[0] != v[0] or u[0] == 'Optimal' and abs(u[1] - v[1]) > 1e-6 * (1 + abs(u[1])) or not j['guarantee']: bad += 1; print('BAD 種', seed - 1, b, u, v, j, flush=True)
            # 案 (A): 前処理の前で畳んだ行を前処理の記録で直し、前処理の後の問題に足しても最適値が変わらない
            if b == 'o' and os.path.exists(f'{d}/x.p.log') and os.path.exists(f'{d}/x.p.mps'):
                r = subprocess.run([sys.executable, '-B', A + '/translate.py', f'{d}/x.o.mps', c + '/out.mps', f'{d}/x.p.mps', f'{d}/x.p.log', c + '/A.mps'], capture_output=True, text=True)
                if r.returncode: err += 1; print('ERR 直し 種', seed - 1, r.stderr[-300:], flush=True); continue
                k = json.loads(r.stdout.splitlines()[-1]); u, v = mip(f'{d}/x.p.mps'), mip(c + '/A.mps'); TR['問題'] += 1; TR['行'] += k['rows']; TR['緩めた'] += k['relaxed']; TR['捨てた'] += k['none']; TR['S'] += any(l[0] == 'S' for l in open(f'{d}/x.p.log')); TR['P'] += any(l[0] == 'P' for l in open(f'{d}/x.p.log')); TR['N'] += any(l[0] == 'N' for l in open(f'{d}/x.p.log'))
                if u[0] != v[0] or u[0] == 'Optimal' and abs(u[1] - v[1]) > 1e-6 * (1 + abs(u[1])): bad += 1; print('BAD 直し 種', seed - 1, u, v, k, flush=True)
print(f'戻した行のある問題 {ran} {kinds} (試し {tried}、種の終わり {seed})、食い違い {bad}、台本の失敗 {err}、戻した行 {rows}、LP の値が上がった {gain}、案 A の直し {TR}')
