"""lp_fuzz_wide.py mip の食い違いの仕分け (HEAD5 の依頼、2026-12-27): python3 wclass.py 種...
種ごとに、HiGHS (前処理あり・前処理なしで許容 1e-9) と当方 (4T・1T) の点の整数の組を固定し、残りの連続列の LP を有理数の単体法
(analysis/widecoef_20261224/exact032/exbb.py の lp) で解く。行の緩めは 0・相対 1e-9・相対 1e-6 の 3 段で、相対の尺度は行の最大の活動
Σ|a_ij|·max(|lo_j|,|up_j|) (1 未満なら 1)。出力は 1 種 1 行の JSON (各点の主張した値と、3 段の緩めでの LP の最適値。None は実行不能)。
判定: 緩め 0 か相対 1e-9 の同じ段で、HiGHS の組の LP の値が当方の組の LP の値より相対 1e-9 を超えて良ければ「誤答」、ほかは「許容の境目」。"""
import json, os, subprocess, sys
from fractions import Fraction as F
sys.path[:0] = ['/home/user/enomoto_solver/analysis/widecoef_20261224/exact032']
import exbb, highspy
Q = '/home/user/enomoto_solver/scripts/lp_fuzz_wide.py'; g = {'__name__': 'x', '__file__': Q}; exec(compile(open(Q).read(), Q, 'exec'), g)
inf = float('inf')


def hx(p, strict):
    """lp_fuzz_wide の highs と同じ設定で解き、点を返す"""
    lo, up, it, c, rows = p
    h = highspy.Highs(); h.setOptionValue('output_flag', False); h.setOptionValue('mip_rel_gap', 0.0); h.setOptionValue('threads', 1); h.setOptionValue('time_limit', 20.0)
    if strict:
        h.setOptionValue('presolve', 'off')
        for o in ('primal_feasibility_tolerance', 'dual_feasibility_tolerance', 'mip_feasibility_tolerance'): h.setOptionValue(o, 1e-9)
    for j, (l, u) in enumerate(zip(lo, up)):
        h.addVar(l, u); h.changeColCost(j, c[j])
        if it[j]: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for r, l, u in rows:
        h.addRow(l if l > -inf else -highspy.kHighsInf, u if u < inf else highspy.kHighsInf, len(r), [j for j, _ in r], [v for _, v in r])
    h.run()
    if h.getModelStatus() != highspy.HighsModelStatus.kOptimal: return None
    return list(h.getSolution().col_value)


def fixlp(p, x, rel):
    """x の整数の組を固定した LP を、行を rel × 最大の活動だけ緩めて有理数で解く。最適値 (float) か None (実行不能)"""
    lo, up, it, c, rows = p
    L = [F(round(v)) if i else F(a) for v, i, a in zip(x, it, lo)]; U = [F(round(v)) if i else F(b) for v, i, b in zip(x, it, up)]
    if any(i and not (a - 1e-9 <= round(v) <= b + 1e-9) for v, i, a, b in zip(x, it, lo, up)): return None
    A, B = [], []
    for r, l, u in rows:
        d = {}
        for j, v in r: d[j] = d.get(j, F(0)) + F(v)
        m = max(sum(abs(v) * max(abs(F(lo[j])), abs(F(up[j]))) for j, v in d.items()), F(1)); e = F(rel) * m
        if u < inf: A.append(d); B.append(F(u) + e)
        if l > -inf: A.append({j: -v for j, v in d.items()}); B.append(-(F(l) - e))
    r = exbb.lp(L, U, [F(v) for v in c], A, B)
    return None if r is None else float(r[0])


RELS = (('0', 0), ('1e-9', F(1, 10**9)), ('1e-6', F(1, 10**6)))
if __name__ == '__main__':
    for s in map(int, sys.argv[1:]):
        p = g['gen'](s, True); pts = {}
        for nm, st in (('highs', False), ('highs_strict', True)):
            x = hx(p, st)
            if x is not None: pts[nm] = (sum(a * v for a, v in zip(p[3], x)), x)
        for t in ('4', '1'):  # 解き手は札とスレッド数を一度読んで覚えるので、別のプロセス (wone.py) で解く
            base = {k: v for k, v in os.environ.items() if not k.startswith('ENOMOTO_')}
            r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'wone.py'), str(s)], env={**base, 'ENOMOTO_MIP_THREADS': t}, capture_output=True, text=True, cwd='/', timeout=300)
            q = json.loads([l for l in r.stdout.splitlines() if l.startswith('{')][-1]); st, ob, x = q['status'], q['obj'], q['x']
            pts[f'ours{t}T'] = (ob, x) if x is not None else (f'{st} {ob}', None)
        out = {'seed': s}
        for k, (ob, x) in pts.items():
            out[k] = {'claimed': ob, **({nm: fixlp(p, x, rel) for nm, rel in RELS} if x is not None else {})}
        # 同じ緩めの段で、HiGHS の組の LP の値が当方の組の LP の値 (当方の組が実行不能なら当方の主張した値) より相対 1e-9 を超えて良いか
        tol = lambda z: 1e-9 * (1 + abs(z)); vd = '許容の境目'
        for nm in ('0', '1e-9'):
            ov = [v.get(nm) if v.get(nm) is not None else v['claimed'] for k, v in out.items() if k.startswith('ours') and isinstance(v.get('claimed'), float)]
            hv = [v[nm] for k, v in out.items() if k.startswith('highs') and v.get(nm) is not None]
            if ov and hv and min(hv) < min(ov) - tol(min(ov)): vd = f'誤答 (緩め {nm})'; break
        if not any(k.startswith('ours') and isinstance(v.get('claimed'), float) for k, v in out.items()): vd = '解けず'
        out['verdict'] = vd
        print(json.dumps(out, ensure_ascii=False), flush=True)
