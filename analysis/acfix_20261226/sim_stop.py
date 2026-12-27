"""ACFIX の中心の止め方の試算 (HEAD5 12-27、Ei45): python3 sim_stop.py scank2.jsonl。記録 k の推移 (反復, F, 手間, q, g) から、窓を置かない規則で止めた反復と、
その時点の F (最大の F と比べる)・手間 (全部の手間と比べる) を出す。規則:
- 固定がまだ 0 本: q = g / (|d_j| × 幅) の最小 (1 未満で固定) の、始めからの最小値 m_k を見る。始めの有限の値 m_0 からの平均の下がり ρ = ln(m_0 / m_k) / k で、
  1 を割るまでの残りの反復 ln(m_k) / ρ を見積もり、それがここまでの反復の数 k を越えたら止める (ρ <= 0 なら無限大で止める)。q が無限大 (証明に使える列がない) でも止める。
- 固定が出た後: 最後に F が増えた反復 k_f から、増えずに過ぎた反復 k - k_f が k_f を越えたら止める。"""
import json, math, sys
rows = [json.loads(l) for l in open(sys.argv[1])]
def sim(tr, mink=1):
    m0 = None; m = math.inf; kf = None; bestF = 0
    for i, (it, F, w, q, g) in enumerate(tr):
        k = int(it)
        if F > bestF: bestF = F; kf = k
        if bestF > 0:
            if k - kf > kf: return k, bestF, w
            continue
        if not math.isfinite(q):
            if k >= mink: return k, 0, w
            continue
        m = min(m, q)
        if m0 is None: m0 = q; k0 = k
        if k - k0 < 1: continue
        rho = math.log(m0 / m) / (k - k0)
        rem = math.log(m) / rho if rho > 0 else math.inf
        if m >= 1 and rem > k: return k, 0, w
    return int(tr[-1][0]) if tr else 0, bestF, tr[-1][2] if tr else 0
tw = tf = sw = 0.0
for r in rows:
    for t in r["traj"][:1]:
        tr = t["tr"]
        if not tr: print(f"{r['problem'][:24]:24s} 反復なし"); continue
        k, F, w = sim(tr)
        W = tr[-1][2]; tw += W; sw += w
        print(f"{r['problem'][:24]:24s} 最大 F {t['best']:6d} 全 {int(tr[-1][0]):3d} 反復 手間 {W:7.2f} → 止め {k:3d} 反復 F {F:6d} 手間 {w:7.2f}")
print(f"手間の合計 {tw:.1f} → {sw:.1f}")
