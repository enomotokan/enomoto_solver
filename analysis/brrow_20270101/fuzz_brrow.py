"""行の分枝 (ENOMOTO_MIP_BRROW) の誤答さがし: python fuzz_brrow.py 問題数 開始seed スレッド数
既にある fuzz は根で解ける問題がほとんどなので、木が要る大きさの問題 (整数係数の多次元ナップサック・被覆・分割・等式と一般整数・連続列まじり・
対称な箱詰め) を作る。1 スレッド 1e-9 の相対ギャップで HiGHS と最適値・実行可能かを突き合わせ、返した解が元の行・境界・整数を満たすかも見る。
最後に行で分けた節の合計 (標準エラーの `BRROW:` から) を出す: 0 なら試したことにならない"""
import os, random, re, sys, time, tempfile
import highspy
from enomoto_solver import Model
inf = float("inf"); os.environ.setdefault("ENOMOTO_MIP_LOG", "1")
def gen(seed):
    g = random.Random(seed); k = seed % 7 if seed < 100000 else 7 + seed % 3  # 10 万からは、同じ係数の行・クリークがあって木が要る型
    lo, up, c, it, rows, rl, ru = [], [], [], [], [], [], []
    def col(l, u, co, i=True): lo.append(float(l)); up.append(float(u)); c.append(float(co)); it.append(i); return len(lo) - 1
    def row(r, l, u): rows.append(r); rl.append(l); ru.append(u)
    if k == 0:    # 多次元ナップサック (0-1)
        n, m = g.randint(18, 35), g.randint(3, 7)
        for _ in range(n): col(0, 1, -g.randint(20, 99))
        for _ in range(m):
            r = [(j, float(g.randint(5, 60))) for j in range(n)]; row(r, -inf, float(int(sum(a for _, a in r) * .4)))
    elif k == 1:  # 一般整数の被覆
        n, m = g.randint(8, 18), g.randint(5, 10)
        for _ in range(n): col(0, g.randint(2, 20), g.randint(5, 40))
        for _ in range(m):
            r = [(j, float(g.randint(1, 15))) for j in range(n) if g.random() < .6] or [(0, 1.0)]
            row(r, float(int(sum(a * up[j] for j, a in r) * g.uniform(.2, .6))), inf)
    elif k == 2:  # 集合の被覆・詰め合わせと個数の行
        n, m = g.randint(20, 40), g.randint(15, 30)
        for _ in range(n): col(0, 1, g.randint(8, 14))
        for _ in range(m): row([(j, 1.0) for j in g.sample(range(n), g.randint(3, 6))], float(g.randint(1, 2)), inf)
        row([(j, 1.0) for j in range(n)], -inf, float(n // 2)); row([(j, 2.0) for j in g.sample(range(n), n // 2)], 2.0 * (n // 8), 2.0 * (n // 3))
    elif k == 3:  # 両側の行・負の係数・負の下限
        n, m = g.randint(8, 16), g.randint(4, 8)
        for _ in range(n): col(-g.randint(0, 6), g.randint(1, 9), g.randint(-20, 20))
        x0 = [g.randint(int(l), int(u)) for l, u in zip(lo, up)]
        for _ in range(m):
            r = [(j, float(g.choice([-9, -6, -4, -3, 2, 3, 5, 7, 8]))) for j in range(n) if g.random() < .6]
            if len(r) < 2: continue
            v = sum(a * x0[j] for j, a in r); row(r, float(v - g.randint(0, 4)), float(v + g.randint(0, 4)))
    elif k == 4:  # 連続列まじり (固定費)
        n = g.randint(8, 16)
        y = [col(0, 1, g.randint(30, 90)) for _ in range(n)]; x = [col(0, 30, g.randint(1, 9), False) for _ in range(n)]
        for a, b in zip(x, y): row([(a, 1.0), (b, -float(g.randint(10, 30)))], -inf, 0.0)
        for _ in range(3): row([(a, 1.0) for a in g.sample(x, n * 2 // 3)], float(g.randint(20, 60)), inf)
        row([(b, 1.0) for b in y], -inf, float(n - 2)); row([(b, float(g.randint(2, 9))) for b in y], -inf, float(4 * n)); row([(b, .5) for b in g.sample(y, n // 2)], .5, inf)
    elif k == 5:  # 箱詰め (対称)
        I, B = g.randint(5, 8), g.randint(3, 4); w = [g.randint(3, 12) for _ in range(I)]; C = max(max(w), int(sum(w) / (B - 1.3)))
        y = [col(0, 1, 1) for _ in range(B)]; x = [[col(0, 1, 0) for _ in range(B)] for _ in range(I)]
        for i in range(I): row([(x[i][b], 1.0) for b in range(B)], 1.0, 1.0)
        for b in range(B): row([(x[i][b], float(w[i])) for i in range(I)] + [(y[b], -float(C))], -inf, 0.0)
    elif k == 7:  # 多肢選択の多次元ナップサック (各組から 1 つ、等式または以下)
        G, K, m = g.randint(8, 12), g.randint(4, 6), g.randint(3, 5); x = [[col(0, 1, -g.randint(20, 99)) for _ in range(K)] for _ in range(G)]
        for q in x: row([(j, 1.0) for j in q], 1.0 if g.random() < .5 else -inf, 1.0)
        for _ in range(m):
            r = [(j, float(g.randint(5, 60))) for q in x for j in q]; row(r, -inf, float(int(sum(a for _, a in r) / K * g.uniform(.75, .95))))
    elif k == 8:  # クリークの重なった詰め合わせとナップサック (補数の文字も)
        n = g.randint(30, 45)
        for _ in range(n): col(0, 1, -g.randint(30, 60))
        for _ in range(n):
            r = g.sample(range(n), g.randint(3, 7)); neg = {j for j in r if g.random() < .15}; row([(j, -1.0 if j in neg else 1.0) for j in r], -inf, 1.0 - len(neg))
        for _ in range(3): r = [(j, float(g.randint(5, 40))) for j in range(n)]; row(r, -inf, float(int(sum(a for _, a in r) * .15)))
    elif k == 9:  # 個数の行 (0-1 と一般整数) と等式・両側のナップサック
        n = g.randint(20, 30)
        for _ in range(n): col(0, g.choice([1, 1, 1, 3]), g.randint(-50, 50))
        for _ in range(g.randint(4, 7)):
            r = g.sample(range(n), g.randint(5, 10)); q = float(g.choice([1, 1, 2])); b = g.randint(2, 4); row([(j, q) for j in r], q * (b - g.randint(0, 2)), q * b)
        for _ in range(2): r = [(j, float(g.randint(11, 97))) for j in range(n)]; b = int(sum(a for _, a in r) * .35); row(r, float(b - g.randint(0, 6)), float(b))
    else:         # 割り当て (GAP)
        A, J = g.randint(3, 4), g.randint(7, 11); x = [[col(0, 1, g.randint(10, 40)) for _ in range(J)] for _ in range(A)]
        for j in range(J): row([(x[a][j], 1.0) for a in range(A)], 1.0, 1.0)
        for a in range(A):
            r = [(x[a][j], float(g.randint(5, 25))) for j in range(J)]; row(r, -inf, float(int(sum(v for _, v in r) / A * g.uniform(.85, 1.1))))
    return lo, up, c, it, rows, rl, ru
def highs(lp):
    lo, up, c, it, rows, rl, ru = lp; h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("mip_rel_gap", 1e-9); h.setOptionValue("threads", 1)
    for j in range(len(lo)):
        h.addVar(lo[j], up[j]); h.changeColCost(j, c[j])
        if it[j]: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for r, l, u in zip(rows, rl, ru): h.addRow(l, u, len(r), [a for a, _ in r], [b for _, b in r])
    h.run(); return {"Optimal": "optimal", "Infeasible": "infeasible"}.get(h.modelStatusToString(h.getModelStatus())), h.getInfo().objective_function_value
def ours(lp, th):
    lo, up, c, it, rows, rl, ru = lp; M = Model(); x = [M.add_variable(int if i else float, l, u) for i, l, u in zip(it, lo, up)]
    M.set_objective(sum(a * v for a, v in zip(c, x)))
    for r, l, u in zip(rows, rl, ru):
        e = sum(a * x[j] for j, a in r)
        if l == u: M.add_constraint(e == l)
        else:
            if l > -inf: M.add_constraint(e >= l)
            if u < inf: M.add_constraint(e <= u)
    s = M.solve(mip_rel_gap=1e-9, threads=th, time_limit=8)
    return s.status, s.objective, [v.value for v in x] if s.objective is not None else None, s.best_bound
def feas(lp, x):
    lo, up, c, it, rows, rl, ru = lp
    return all(l - 1e-6 <= v <= u + 1e-6 and (not i or abs(v - round(v)) < 1e-5) for v, l, u, i in zip(x, lo, up, it)) and \
        all(l - 1e-5 <= sum(a * x[j] for j, a in r) <= u + 1e-5 for r, l, u in zip(rows, rl, ru))
if __name__ == "__main__":
    N, s0, th = map(int, sys.argv[1:4]); bad = 0; t0 = time.time(); st = {}; ex = ""
    log = tempfile.TemporaryFile(mode="w+b"); err = os.dup(2); tot = [0] * 6; outfd = os.dup(1)
    for seed in range(s0, s0 + N):
        lp = gen(seed); hs, ho = highs(lp)
        sys.stdout.flush(); log.seek(0); log.truncate(); os.dup2(log.fileno(), 2); os.dup2(log.fileno(), 1)
        try: o, oo, x, bb = ours(lp, th)
        finally: sys.stdout.flush(); os.dup2(err, 2); os.dup2(outfd, 1)
        log.seek(0); txt = log.read().decode(errors="replace")
        for m in re.finditer(r"BRROW: nodes (\d+) selections_with_rows (\d+) branched_on_rows (\d+) row_sides_closed (\d+) rows_strong_branched (\d+) row_candidates (\d+)", txt): last = list(map(int, m.groups()))
        for m in re.finditer(r"expr_branched (.*)", txt): ex = m.group(1)  # プロセス通しの数
        if "BRROW: nodes" in txt: prev = tot; tot = [tot[0] + last[0]] + last[1:]  # 2 つ目からはプロセス通しの数
        st[o] = st.get(o, 0) + 1
        if o == "time_limit":  # 8 秒で未了 (`f` は木が膨らむ): 下界・暫定解が正しい側にあるかだけを見る
            e = 1e-6 * max(1, abs(ho)); wrong = (hs == "infeasible" and x) or (hs == "optimal" and ((bb is not None and bb > ho + e) or (x and (oo < ho - e or not feas(lp, x)))))
            if wrong: bad += 1; print(f"BAD seed {seed} (未了): highs {hs} {ho} ours {oo} bound {bb}", flush=True)
            continue
        if o != hs or (o == "optimal" and (abs(oo - ho) > 1e-6 * max(1, abs(ho)) or not feas(lp, x))):
            bad += 1; print(f"BAD seed {seed} kind {seed % 7}: highs {hs} {ho} ours {o} {oo} feas {x and feas(lp, x)}", flush=True)
    print(f"{N} 問 (seed {s0}〜, {th}T): 誤り {bad}、{st}、節 {tot[0]}・行で分けた節 {tot[2]}・片側が閉じた行 {tot[3]}・強分枝した行 {tot[4]}、{time.time() - t0:.0f} 秒")
    print(f"  式で分けた節・式の数: {ex}")
    sys.exit(bad > 0)
