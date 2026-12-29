"""根の LP の下界の打ち切り (ENOMOTO_MIP_ROOTLP_BDSTOP) が働く小さな MIP の fuzz: python3 mip_fuzz_rootbd.py 件数 [開始シード] [--threads T] [--jobs J] [--log 置き場]
始めの解があり、根の LP の途中で双対の下界が打ち切り値に届きやすい形 (目的が粗い格子の被覆・割り当て・一般整数・連続列つき・解が見つけにくい等式・実行不能) を作り、札なしの厳密な答えと突き合わせる。
下界は毎反復見る (ENOMOTO_T_ROOTBD_EVERY=0)。腕: exact (ギャップ 0)、gap (相対ギャップ 0.02〜0.5、種で決まる)、cut (利用者の打ち切り値 ENOMOTO_MIP_CUTOFF。目的の定数をずらし、最適値が打ち切り値の下・同じ・上にくるようにする)。
見るもの: 状態、返した解が行・境界・整数を満たし目的値と合うこと、値が最適値 (gap ならその幅の中) であること、下界が真の最適値を越えないこと。cut で打ち切り値より良い解がなければ infeasible で解なし。
打ち切りが起きた求解の数を腕ごとに出す (0 なら試験になっていない)。bad が 1 件でもあれば終了コード 1。"""
import json, os, random, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
CUT = 1000.0; inf = float("inf"); av = sys.argv[1:]
opt = lambda n, d: av[av.index(n) + 1] if n in av else d  # noqa: E731
def gen(sd):
    """(列 [(下限, 上限, 整数か)], 目的の係数, 定数, 最大化か, 行 [({列: 係数}, 下, 上)])"""
    g = random.Random(f"rootbd{sd}"); k = g.choice(["cover", "cover", "wcover", "assign", "genint", "mixed", "pack", "infeas", "eq", "eq"]); n, m = g.randint(6, 40), g.randint(5, 40); V, c, R = [], [], []
    if k in ("cover", "wcover", "infeas"):
        w = [1] if k != "wcover" else g.choice([[1, 2], [5], [3, 6, 9], [1, 1, 1, 2]])
        for _ in range(n): V.append((0, 1, True)); c.append(g.choice(w))
        for _ in range(m): S = g.sample(range(n), min(n, g.randint(2, 6))); R.append(({j: 1 for j in S}, g.choice([1, 1, 1, min(2, len(S))]), inf))
        if k == "infeas": S = g.sample(range(n), 5); R += [({j: 1 for j in S}, 3, inf), ({j: 1 for j in S[:4]}, -inf, 1), ({S[4]: 1, S[0]: 1}, -inf, 1)]
    elif k == "assign":
        a, b = g.randint(3, 6), g.randint(2, 5); w = g.choice([[1, 2], [1, 2, 3], [10, 20]]); V = [(0, 1, True)] * (a * b); c = [g.choice(w) for _ in V]
        for i in range(a): R.append(({i * b + j: 1 for j in range(b)}, 1, 1))
        for j in range(b): R.append(({i * b + j: g.choice([1, 2, 3]) for i in range(a)}, -inf, g.randint(2 * a // b + 1, 3 * a)))
    elif k in ("genint", "mixed"):
        for j in range(n): lo = g.randint(-5, 5); V.append((lo, lo + g.choice([1, 3, 10, 1000]), k == "genint" or g.random() < 0.6)); c.append(g.choice([1, 2, 3]) if V[-1][2] or g.random() < 0.3 else 0)
        for _ in range(m):
            S = g.sample(range(n), min(n, g.randint(2, 6))); r = {j: g.choice([1, 1, 2, 3, -1]) for j in S}; x = {j: g.randint(V[j][0], min(V[j][1], V[j][0] + 4)) for j in S}; R.append((r, sum(v * x[j] for j, v in r.items()) - g.randint(0, 2), inf))
    elif k == "eq":  # 解が見つけにくい等式 (暫定解なしで根の LP に入る)
        n = g.randint(12, 22); V = [(0, g.choice([1, 1, 1, 2]), True) for _ in range(n)]; x = [g.randint(0, v[1]) for v in V]; w = g.choice([[1, 2], [1, 2, 3], [4, 8]]); c = [g.choice(w) for _ in V]
        for _ in range(g.randint(2, 3)): r = {j: g.randint(1, 25) for j in range(n)}; b = sum(v * x[j] for j, v in r.items()); R.append((r, b, b))
    else:
        for _ in range(n): V.append((0, 1, True)); c.append(-g.choice([1, 1, 2]))
        for _ in range(m): S = g.sample(range(n), min(n, g.randint(2, 6))); R.append(({j: 1 for j in S}, -inf, g.choice([1, 1, 2])))
    s = g.choice([1, 1, 1, 0.5, 100, 0.1]); return V, [s * a for a in c], g.choice([0, 0, 7, -13.25, 1e4]), g.random() < 0.3, R
def work(lo, hi, arm, th, ref):
    from enomoto_solver import Model
    ref = {int(a): b for a, b in json.load(open(ref)).items()} if ref != "-" else {}
    for sd in range(lo, hi):
        V, c, off, mx, R = gen(sd); g = random.Random(f"arm{sd}"); gap = 0.0; sg = -1 if mx else 1
        if arm.startswith("gap"): gap = g.choice([0.02, 0.1, 0.5])
        if arm.startswith("cut"):  # 打ち切り値は値の目的の向きで CUT。目的の定数を、最適値が打ち切り値の d だけ良い側にくるようにずらす
            z = ref[sd]
            if z["s"] != "optimal": continue
            st = min((abs(a) for a in c if a), default=1); d = g.choice([-1, -0.5, 0, 0.5, 1, 2, 5]) * st; off = CUT - sg * d - (z["o"] - off); mx = z["mx"]
        m = Model(); x = [m.add_variable(int if i else float, a, b) for a, b, i in V]
        for r, a, b in R:
            e = sum(float(v) * x[j] for j, v in r.items())
            if a == b: m.add_constraint(e == a)
            elif a > -inf: m.add_constraint(e >= a)
            else: m.add_constraint(e <= b)
        e = sum(sg * a * x[j] for j, a in enumerate(c)) + off; m.set_objective(e, *(["maximize"] if mx else []))
        sys.stderr.write(f"\n@@SEED {sd}\n"); sys.stderr.flush()
        s = m.solve(mip_rel_gap=gap, threads=th, log=False); y = None
        if s.objective is not None:
            y = [v.value for v in x]; t = 1e-5
            ok = all(a - t <= v <= b + t and (not i or abs(v - round(v)) < t) for v, (a, b, i) in zip(y, V)) and all(a - t * 10 <= sum(v * y[j] for j, v in r.items()) <= b + t * 10 for r, a, b in R) and abs(sum(sg * a * y[j] for j, a in enumerate(c)) + off - s.objective) <= 1e-6 * max(1, abs(s.objective))
        else: ok = True
        print(json.dumps(dict(sd=sd, s=s.status, o=s.objective, b=s.best_bound, g=gap, off=off, mx=mx, ok=ok)), flush=True)
def main():
    N, st = int(av[0]), int(av[1]) if len(av) > 1 and av[1][0] != "-" else 0; th, J = int(opt("--threads", os.environ.get("ENOMOTO_MIP_THREADS", "1"))), int(opt("--jobs", "4")); D = opt("--log", tempfile.mkdtemp()); os.makedirs(D, exist_ok=True); nb = 0
    def arm(a, bd, ref="-"):
        def one(k):
            lo, hi = st + N * k // J, st + N * (k + 1) // J; e = dict(os.environ, OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_THREADS=str(th), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_ROOTLP_BDSTOP=str(bd), ENOMOTO_T_ROOTBD_EVERY=os.environ.get("ENOMOTO_T_ROOTBD_EVERY", "0"))
            if a.startswith("cut"): e["ENOMOTO_MIP_CUTOFF"] = str(CUT)
            f = f"{D}/{a}{bd}_{k}.err"
            with open(f, "w") as o: r = subprocess.run([sys.executable, __file__, "--work", str(lo), str(hi), a, str(th), ref], env=e, stdout=subprocess.PIPE, stderr=o, text=True)
            L = {}; H = {}; H2 = set(); cur = None
            for l in r.stdout.splitlines(): q = json.loads(l); L[q["sd"]] = q
            for l in open(f, errors="replace"):
                if l.startswith("@@SEED"): cur = int(l.split()[1])
                elif "Lagrangian bound of the unfinished root LP" in l: H[cur] = "none" if "incumbent None" in l else "inc"
                elif "ROOTBD hit" in l: H2.add(cur)
            if r.returncode: print("crash", a, bd, k, r.returncode, "種", cur)
            return L, H, H2, r.returncode
        L, H, H2, rc = {}, {}, set(), 0
        with ThreadPoolExecutor(J) as x:
            for a1, b1, c1, r in x.map(one, range(J)): L.update(a1); H.update(b1); H2 |= c1; rc |= r
        return L, H, H2, rc
    T, *_, rc = arm("exact", 0); nb += bool(rc); ref = f"{D}/ref.json"; json.dump(T, open(ref, "w")); eps = lambda z: 1e-6 * max(1, abs(z))  # noqa: E731
    for a in ("exact", "gap", "cut"):
        for bd in ([1] if a == "exact" else [0, 1]):
            L, H, H2, rc = arm(a, bd, ref); nb += bool(rc); bad = 0; cnt = {}
            for sd, q in L.items():
                t = T[sd]; z = t["o"]; sg = -1 if q["mx"] else 1; e = []; cnt[q["s"]] = cnt.get(q["s"], 0) + 1
                if not q["ok"]: e.append("解が行を満たさない")
                if z is not None: z = sg * (z - t["off"] + q["off"])
                o, b = (None if q["o"] is None else sg * q["o"]), (None if q["b"] is None else sg * q["b"]); lim = sg * CUT
                if t["s"] != "optimal": e += [] if q["s"] == t["s"] else ["状態"]
                elif a == "cut" and z >= lim - 1e-9 * abs(lim): e += [] if q["s"] == "infeasible" and o is None else ["打ち切り値より良い解はないはず"]
                elif q["s"] != "optimal" or o is None: e.append("状態")
                else:
                    if o < z - eps(z) or o > z + q["g"] * max(1, abs(o), abs(z)) + eps(z): e.append("値")
                    if b is not None and b > z + eps(z): e.append("下界が最適値を越える")
                    if b is not None and o - b > q["g"] * max(1, abs(o), abs(b)) + eps(z): e.append("下界と値の差がギャップより大きい")
                if e: bad += 1; print("bad", a, bd, "種", sd, e, q, "真", t, "打ち切り", H.get(sd), flush=True)
            n1, n2 = sum(v == "inc" for v in H.values()), sum(v == "none" for v in H.values()); print(f"{a} bd={bd}: {len(L)} 件 {cnt} 下界が届いた求解 {len(H2)}、根を閉じた求解 {len(H)} (暫定解あり {n1}・なし {n2})、届いたが閉じず (同時実行の相手が先に解き終えたなど) {len(H2 - set(H))}  bad {bad}", flush=True); nb += bad
    print(f"bad {nb} of {N}"); sys.exit(nb > 0)
if __name__ == "__main__":
    if av[0] == "--work": work(int(av[1]), int(av[2]), av[3], int(av[4]), av[5])
    else: main()
