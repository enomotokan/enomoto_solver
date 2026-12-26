"""run.py と rejudge.py の判定。最大化 (HiGHS の記録の sense が -1) は値の符号を反して最小化として見る。

真の値: HiGHS (ギャップ 0) が最適まで解けたらその値 (丸めて行で確かめたもの)、解けなければ別の表 (MF_TRUE_EXTRA に
コンマ区切りで置き場を書く。箱詰めは analysis/packalns_20261225/bp_true.json の全探索の値) の値。
誤りの種類:
  worse      最適と言った値が真の値より悪い
  better     見つけた解の値が真の値より良い (解が行を破るか、真の値が誤り)
  infeas     実行不能の食い違い
  bound      下界が真の値を越えた (時間切れでも)
  solviol    解が元の行を破る (run.py が付ける)
  lt_hbound  見つけた解の値が HiGHS の下界より良い (真の値が決まらない問題でも見る)
  gt_hinc    下界が HiGHS の暫定解の値を越えた
  worse_hinc 最適と言った値が HiGHS の暫定解より悪い
known: 真の値が決まった (HiGHS 最適・別の表・HiGHS 実行不能) か。誤り 0 の数えの分母はこれが真の問題だけ。
"""
import json, os
import numpy as np
TOL = 1e-6


def check(lp, x):
    """解 x の、元の行・境界・整数性の破れの最大と目的値。"""
    x = np.asarray(x, float); A = lp.a_matrix_; ac = np.zeros(lp.num_row_)
    st, ix, vl = np.array(A.start_), np.array(A.index_), np.array(A.value_)
    for j in range(lp.num_col_): ac[ix[st[j]:st[j + 1]]] += vl[st[j]:st[j + 1]] * x[j]
    v = max(0.0, float(np.max(np.array(lp.row_lower_) - ac, initial=0)), float(np.max(ac - np.array(lp.row_upper_), initial=0)),
            float(np.max(np.array(lp.col_lower_) - x, initial=0)), float(np.max(x - np.array(lp.col_upper_), initial=0)))
    it = [j for j, t in enumerate(lp.integrality_) if int(t) == 1]
    if it: v = max(v, float(np.max(np.abs(x[it] - np.round(x[it])))))
    return v, float(np.dot(lp.col_cost_, x) + lp.offset_)


def _load(p):
    d = json.load(open(p)); out = {}
    it = d.items() if isinstance(d, dict) else ((e.get('name'), e) for e in d)
    for k, v in it:
        if isinstance(v, dict): v = next((v[q] for q in ('true', 'opt', 'optimum', 'value', 'z') if q in v), None)
        if isinstance(v, (int, float)): out[str(k).rsplit('.mps', 1)[0]] = float(v)
    return out


EXTRA = {}
for p in filter(None, os.environ.get('MF_TRUE_EXTRA', '').split(',')): EXTRA.update(_load(p))


def judge(name, h, r):
    """h: HiGHS の記録、r: 我々の記録 (status, objective, bound)。(真の値, known, 誤りの一覧) を返す。solviol は含めない"""
    bad = []; st = str(r.get('status')).lower(); hs = h.get('status')
    tv = h.get('true') if hs == 'Optimal' else None
    if tv is None: tv = EXTRA.get(name)
    sg = -1.0 if h.get('sense', 1) == -1 else 1.0  # 最大化は符号を反す (下界は上界になる)
    neg = lambda v: None if v is None else sg * v
    tv0 = tv; tv = neg(tv)
    ob, bd = neg(r.get('objective')), neg(r.get('bound'))
    has_sol = st in ('optimal', 'time_limit', 'node_limit') and ob is not None
    t = lambda v: TOL * max(1.0, abs(v))
    if tv is not None:
        if st == 'optimal' and ob is not None and ob > tv + t(tv): bad.append('worse')
        if has_sol and ob < tv - t(tv): bad.append('better')
        if st == 'infeasible': bad.append('infeas')
        if bd is not None and bd > tv + t(tv): bad.append('bound')
    elif hs == 'Infeasible' and has_sol: bad.append('infeas')
    if hs not in ('Optimal', 'Infeasible'):
        hb, hi = neg(h.get('bound')), neg(h.get('objective'))
        if hb is not None and abs(hb) < 1e30 and has_sol and ob < hb - t(hb): bad.append('lt_hbound')
        if hi is not None and abs(hi) < 1e30:
            if bd is not None and bd > hi + t(hi): bad.append('gt_hinc')
            if st == 'optimal' and ob is not None and ob > hi + t(hi): bad.append('worse_hinc')
    known = tv is not None or hs == 'Infeasible'
    return tv0, known, bad
