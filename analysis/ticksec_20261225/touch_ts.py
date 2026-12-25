"""触った数 (lp_touch) と関数ごとの標本: 1 触りあたりの ns と、双対の LU 以外の 秒 ÷ tick が `l` でどう変わるか。python3 touch_ts.py 結果.jsonl ..."""
import json, math, statistics as st, sys
from fn_ts_re import BUILD, LU, LP
W = [3.48, 5.55, 31.7, 84.0, 16.6, 235.0, 9063.0, 2.11, 2.11]
rows = []
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l)
        if not r["tk"]:
            continue
        x = [0.0] * 15; cpu = 0.0
        for k, v in r["tk"].items():
            if k.split(":")[-1] in ("dual", "primal", "dse"):
                cpu += v[1]
                x = [p + q for p, q in zip(x, v[5])]
        fn = r["fn"]; g = lambda s: sum(v for k, v in fn.items() if s in k)
        lp = sum(v for k, v in fn.items() if LP.search(k) and not LU.search(k) and not BUILD.search(k))
        lu = sum(v for k, v in fn.items() if LU.search(k) or BUILD.search(k))
        if cpu > 2:
            rows.append(dict(p=r["problem"], cpu=cpu, lp=lp, lu=lu, x=x, flt=g("chuzc1_filter"), upd=g("dual_update_prefetch"), chk=g("residual_norm") + g("fresh_d_into") + g("compute_rhs_affine")))
ns = lambda s, n: f"{s * 1e9 / n:.1f}" if n > 1e6 and s > 0.15 else "-"
print("| 問題 | LU 以外の秒 | 今の手間 | 比 | `l` の手間 | 比 | 触った数 (1e9) 比のテスト / d の更新 / 行 / 確かめ / 用意 | ns/触り 比のテスト / d の更新 / 確かめ | LU の比 |\n|---|---|---|---|---|---|---|---|---|")
A, B = [], []
for r in sorted(rows, key=lambda r: -r["lp"] / (W[0] * r["x"][0] + W[6] * r["x"][6])):
    x = r["x"]; t0 = (W[0] * x[0] + W[6] * x[6]) * 1e-9; t1 = t0 + W[0] * sum(x[10:15]) * 1e-9
    A.append(r["lp"] / t0); B.append(r["lp"] / t1)
    print(f"| {r['p']} | {r['lp']:.1f} | {t0:.1f} | {A[-1]:.2f} | {t1:.1f} | {B[-1]:.2f} | {' / '.join(f'{v * 1e-9:.2f}' for v in x[10:15])} | {ns(r['flt'], x[10])} / {ns(r['upd'], x[11])} / {ns(r['chk'], x[13])} | {r['lu'] / ((x[7] + x[8]) * 2.11e-9):.2f} |")
sp = lambda v: f"最小 {min(v):.2f}、中央 {st.median(v):.2f}、最大 {max(v):.2f}、log の標準偏差 {st.pstdev([math.log(a) for a in v]):.2f}"
print(f"\n{len(A)} 問。LU 以外の 秒 ÷ tick: 今 {sp(A)} / `l` {sp(B)}")
