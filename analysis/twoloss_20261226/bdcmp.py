"""unitcal_7: 根の間に HiGHS と当方が整数列 (0-1) を固定した組の比べ。python3 bdcmp.py <bt_s{種}.txt と bdo_s{種}.* の置き場>
HiGHS は HIGHS_BDTRACE の印字 (再スタートで消えた列も元の番号で追える)、当方は BD_DUMP。どちらも最適値の少し上の打ち切り値 (HiGHS は最適解) つき"""
import sys, collections
S = sys.argv[1]; OPTV = 19635558.2440195
for s in (1, 2):
    ev = []; last = {}
    for l in open(f"{S}/bt_s{s}.txt"):
        t = l.split()
        if t[0] == "=": continue
        ev.append((int(t[0]), int(t[1]), int(t[2]), float(t[3]), float(t[4]), t[5], t[6], float(t[8]) - float(t[7])))
    H = {}
    for e in ev:
        if e[1]: H.setdefault(e[0], (1 if e[2] == 0 else 0, e[5], e[7]))
    def rd(n): return {int(t[0]): (int(t[1]), float(t[2]), float(t[3])) for t in map(str.split, open(f"{S}/bdo_s{s}.0.{n}"))}
    a, b = rd("presolve_end"), rd("tree_start"); fx = lambda x: x[1] >= x[2]
    O = {j: int(round(b[j][1])) for j in b if b[j][0] and fx(b[j]) and not fx(a[j])}; P = {j: int(round(a[j][1])) for j in a if a[j][0] and fx(a[j])}
    print(f"種 {s}: HiGHS が根で固定 {len(H)} (1 に {sum(v[0] for v in H.values())})、出どころ {dict(collections.Counter(v[1] for v in H.values()))}")
    print(f"  当方が根で固定 {len(O)} (1 に {sum(O.values())})、前処理で固定 {len(P)}")
    print("  HiGHS の組の当方での状態:", dict(collections.Counter("根で固定・同じ値" if O.get(j) == v[0] else "根で固定・逆の値" if j in O else "前処理で固定・同じ値" if P.get(j) == v[0] else "前処理で固定・逆の値" if j in P else "自由" for j, v in H.items())), " 当方だけ:", sum(j not in H for j in O))
    z, *R = open(f"{S}/bdo_s{s}.rc").read().split("\n"); z = float(z); gap = 19635577.88 - z
    rc = {int(t[0]): (int(t[2]), float(t[3])) for t in map(str.split, filter(None, R))}
    F = [j for j in H if j not in O and j not in P]; q = collections.Counter()
    for j in F:
        if j not in rc: q["当方の最後の根の LP で被約費用なし"] += 1; continue
        at, d = rc[j]; d = abs(d); ok = (at == 1) == (H[j][0] == 0)
        q["向きが逆" if not ok else "被約費用が固定に要る額の " + ("9 割以上" if d >= .9 * gap else "5〜9 割" if d >= .5 * gap else "5 割未満")] += 1
    print(f"  当方で自由のままの {len(F)} 本、当方の残り {gap:.0f}:", dict(q))
    g = [v[2] for v in H.values() if v[1] == "redcost"]; print("  HiGHS が被約費用で固定した時の残り (上界 − 下界) ごとの本数:", {f"{k}万以上": sum(k * 1e4 <= x < (k + .5) * 1e4 for x in g) for k in (0, .5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 4.5, 5, 6, 7, 8, 10, 15)}, "当方の残り以上の時", sum(x >= gap for x in g))
    lo = min(g); print(f"  当方の根の LP の被約費用で固定できる 0-1 列の数: 残り {gap:.0f} なら {sum(t[1] >= gap or -t[1] >= gap for j, t in rc.items() if j in H)}、HiGHS の根の終わりの残り {lo:.0f} なら {sum(abs(t[1]) >= lo for j, t in rc.items() if j in H)} (HiGHS の組の中)")
    if len(sys.argv) > 2:  # 元の式に HiGHS の固定 (当方で自由の分) だけを足した式
        nm = []; src = open(sys.argv[2] + "/unitcal_7.mps").read().split("\n"); sec = None
        for l in src:
            if l and l[0] not in " \t*": sec = l.split()[0]; continue
            if sec == "COLUMNS" and "'MARKER'" not in l and l.split() and (not nm or nm[-1] != l.split()[0]): nm.append(l.split()[0])
        k = src.index("ENDATA"); bn = next(l.split()[1] for i, l in enumerate(src) if l[:4] in (" UP ", " LO ", " BV ", " FX "))
        sol = [float(x) for x in open(S + "/uc7.sol")]; print("  最適解と合わない固定", sum(abs(sol[j] - H[j][0]) > 1e-6 for j in F))
        # 同じ列の 2 回目の境界の行は読み手が捨てるので、元の境界の行を消してから足す
        fs = {nm[j] for j in F}; kb = src.index("BOUNDS")
        body = [l for i, l in enumerate(src[:k]) if i <= kb or l.split()[2] not in fs]
        open(sys.argv[2] + f"/unitcal_7_hf{s}.mps", "w").write("\n".join(body + [f" FX {bn} {nm[j]} {H[j][0]}" for j in F] + src[k:]))
