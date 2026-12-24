"""waste.patch の版のログから、LP の主ループで読んだ要素のうち結果に効いた割合を出す。python3 waste_ana.py res_waste0.jsonl ...
問題ごとの割合の単純平均・中央値・最小の 3 問。"""
import gzip, json, re, statistics as st, sys
from pathlib import Path
D = Path(__file__).resolve().parent; L = D.parent / "dynparam_20261223/logs"
X = {}
for f in sys.argv[1:]:
    for r in map(json.loads, open(D / f)):
        s = gzip.open(L / f"{r['tag']}_{r['problem']}_s{r['seed']}_ours.log.gz", "rt", errors="replace").read()
        x = {m[1]: int(m[2]) for m in re.finditer(r"^WASTE (\S+) (\d+)$", s, re.M)}
        if x.get("iter", 0) > 500: X[r["problem"]] = x
R = [("PRICE: 触れた列 / 足した要素", "touched", "price_el"), ("PRICE: 候補に残った / 触れた列", "kept", "touched"), ("PRICE: 全行を見た反復での rho の非零 / 行", "rho_scan_nz", "rho_scan"),
     ("比の検査: 取り出した候補 / 候補", "popped", "cand"), ("d の更新: 歩幅 0 の反復の分 / 更新", "dupd_zero", "dupd"), ("x_B の判定: 実行不能に出入り・残る / 判定した行", "refresh_inf", "refresh"),
     ("並べ替え (permute_out): 非零 / 行", "perm_nz", "perm_el"), ("内積: 相手が非零 / 読んだ要素", "dot_nz", "dot_el"), ("内積: 1 つでも非零 / 回数", "dots_nz", "dots"),
     ("nb_hint の活動量: 非基底のスラックの行 / 読んだ要素", "hint_nb_el", "hint_el"), ("活動量: 誰かが使った / 計算 (hint だけの分を除く)", "act_other_el", "_act"), ("密な PRICE の反復 / 反復", "dense_it", "iter"), ("BIG の反復 / 反復", "big_it", "iter")]
print("問題", len(X))
for t, a, b in R:
    v = []
    for p, x in X.items():
        x["_act"] = x["act_other_el"]
        if x.get(b): v.append((x[a] / x[b], p))
    if v: v.sort(); print(f"{t}: 平均 {st.mean(q for q, _ in v):.3f} 中央 {st.median(q for q, _ in v):.3f} | 小 " + " ".join(f"{p} {q:.3f}" for q, p in v[:3]) + " | 大 " + " ".join(f"{p} {q:.3f}" for q, p in v[-3:]))
print("\n1 反復あたりの要素の数")
K = "price_el touched refresh perm_el axpy_sp axpy_dn dot_el chuzr_el dse hint_el act_other_el build_el freshd_el".split()
print("問題".ljust(22), *(k.rjust(10) for k in K))
for p, x in sorted(X.items()): print(p.ljust(22), *(f"{x[k]/x['iter']:10.1f}" for k in K))
