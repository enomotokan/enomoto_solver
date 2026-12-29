"""既定にした `ENOMOTO_MIP_HO4_ACFIX=df` (費用 0 の内点法の証明で固定) の誤答の確かめ: 固定が実際に出る形を埋め込んだ小さな整数計画を作り、
全列挙で求めた最適値・状態と突き合わせる (HEAD5 の依頼 2026-12-29)。
使い方: python3 analysis/acfix_20261226/fuzz_enum.py 問題数 [開始 seed] [--threads 1] [--env NAME=値,...]
  --env の例: ENOMOTO_MIP_HO4_ACFIX=dft,ENOMOTO_MIP_ROOTLCG=0 (`t` で証明が回った回数・固定の本数を数える 1 行が出る。根の LCG が先に固定しないように切る)
問題ごとに fork した子で解く (環境変数は最初の読みで覚えられるため)。60 秒で返らなければ「止まり」。最後の行が「誤り 0」なら通り。

埋め込み方 (analysis/highsonly_20261123/fuzz_acfix.py と同じ考え): 整数列の組 S と、整数の輪の列 T (長さ 2〜4、幅 1e5、費用 0) を選び、
輪の各辺に y_i − y_{i+1} + Σ_S coef_ij x_j ≥ L_i を足す。全部足すと y が消えて Σ_S (Σ_i coef_ij) x_j ≥ Σ_i L_i になり、
これが S の列を境界に張り付かせる (余り s を付けた組は、張り付かずに締めだけが出る)。伝播は 1 回に 1 ずつしか締まらないので、
行を足し合わせる LP の証明 (内点法の双対) でないと見えにくい。
全列挙: y を除く整数列のすべての組を回す。輪は「足した 1 本の不等式が成り立つ」ことと同じ (y は幅が十分あるので必ず作れる。費用 0 なので目的に効かない)。"""
import argparse, itertools, json, os, random, re, select, signal, sys, tempfile, time
import numpy as np
from enomoto_solver import Model
inf = float("inf")
ap = argparse.ArgumentParser(); ap.add_argument("n", type=int); ap.add_argument("start", type=int, nargs="?", default=0)
ap.add_argument("--threads", type=int, default=1); ap.add_argument("--env", default="")
A = ap.parse_args()
ENV = dict(t.split("=", 1) for t in A.env.split(",") if t)


def gen(seed):
    g = random.Random(seed)
    while True:
        nb = g.randint(5, 10); ni = g.randint(0, 3)
        U = [1] * nb + [g.randint(2, 4) for _ in range(ni)]
        if np.prod([u + 1 for u in U]) <= 150000:
            break
    n0 = nb + ni; lo = [0.0] * n0; up = [float(u) for u in U]; c = [float(g.randint(-9, 6)) for _ in range(n0)]
    rows, rlo, rup, cyc = [], [], [], []  # cyc: (足した係数 {j: a}, 右辺) — 全列挙で使う
    ints = list(range(n0)); g.shuffle(ints); at = set()
    for _ in range(g.randint(1, 2)):
        if len(ints) < 1:
            break
        S = [ints.pop() for _ in range(min(len(ints), g.randint(1, 4)))]
        k = g.randint(2, 4); T = list(range(len(lo), len(lo) + k))
        lo += [0.0] * k; up += [1e5] * k; c += [0.0] * k
        sg = g.choice([1, -1]); slack = 0 if g.random() < 0.7 else g.randint(1, 3)
        tot = {j: 0.0 for j in S}; R = 0.0
        for i in range(k):
            a = {j: float(g.randint(1, 5)) for j in S}
            # sg > 0: y_i − y_{i+1} − Σ a x ≥ −s_i (足すと Σ a x ≤ s)、sg < 0: y_i − y_{i+1} + Σ a x ≥ Σ a u − s_i (足すと Σ a (u − x) ≤ s)
            s_i = slack if i == 0 else 0
            L = (-s_i) if sg > 0 else sum(a[j] * up[j] for j in S) - s_i
            rows.append([(T[i], 1.0), (T[(i + 1) % k], -1.0)] + [(j, -sg * a[j]) for j in S]); rlo.append(float(L)); rup.append(inf)
            for j in S:
                tot[j] += -sg * a[j]
            R += L
        cyc.append((tot, R))
        for j in S:  # 目的は張り付きから離れたい向き
            c[j] = -abs(c[j]) - 1 if sg > 0 else abs(c[j]) + 1
            at.add(j)
    pool = list(range(n0))
    for _ in range(g.randint(1, 4)):  # ナップサック
        xs = g.sample(pool, g.randint(2, min(6, n0)))
        rows.append([(j, float(g.randint(1, 9))) for j in xs]); rlo.append(-inf); rup.append(float(g.randint(8, 30)))
    for _ in range(g.randint(0, 2)):  # 被覆
        xs = g.sample(pool, g.randint(2, min(5, n0)))
        rows.append([(j, float(g.randint(1, 4))) for j in xs]); rlo.append(1.0); rup.append(inf)
    return n0, lo, up, c, rows, rlo, rup, cyc


def enum(p):
    n0, lo, up, c, rows, rlo, rup, cyc = p
    grid = np.array(list(itertools.product(*[range(int(up[j]) + 1) for j in range(n0)])), dtype=float)
    ok = np.ones(len(grid), bool)
    for r, l, u in zip(rows, rlo, rup):
        if any(j >= n0 for j, _ in r):
            continue  # 輪の行は下で足した形で見る
        t = sum(v * grid[:, j] for j, v in r)
        ok &= (t >= l - 1e-9) & (t <= u + 1e-9)
    for tot, R in cyc:
        ok &= sum(v * grid[:, j] for j, v in tot.items()) >= R - 1e-9
    if not ok.any():
        return "infeasible", None
    return "optimal", float((grid[ok] @ np.array(c[:n0])).min())


def solve(p):
    n0, lo, up, c, rows, rlo, rup, cyc = p
    M = Model(); x = [M.add_variable(int, lo[j], up[j]) for j in range(len(lo))]
    M.set_objective(sum(a * v for a, v in zip(c, x)))
    for r, l, u in zip(rows, rlo, rup):
        e = sum(b * x[j] for j, b in r)
        if l > -inf: M.add_constraint(e >= l)
        if u < inf: M.add_constraint(e <= u)
    s = M.solve(mip_rel_gap=1e-9, threads=A.threads, log=False)
    return s.status, s.objective if s.status == "optimal" else None


def child(p):
    rd, wr = os.pipe(); ef = tempfile.TemporaryFile(); pid = os.fork()
    if pid == 0:
        try:
            os.setsid(); d = os.open("/dev/null", os.O_WRONLY); os.dup2(d, 1); os.dup2(ef.fileno(), 2); os.environ.update(ENV)
            os.write(wr, json.dumps(solve(p)).encode())
        finally:
            os._exit(0)
    os.close(wr); ok = select.select([rd], [], [], 60)[0]; b = os.read(rd, 999) if ok else b""; os.close(rd)
    if not ok: os.kill(pid, signal.SIGKILL)
    os.waitpid(pid, 0); ef.seek(0); err = ef.read().decode("utf-8", "replace")
    return (json.loads(b) if b else ["crash" if ok else "止まり", None]), err


bad = 0; t0 = time.time(); fired = fixed = tight = probs_fix = 0; stat = {}
for seed in range(A.start, A.start + A.n):
    p = gen(seed); es, eo = enum(p); (os_, oo), err = child(p)
    stat[es] = stat.get(es, 0) + 1
    tr = re.findall(r"ACFIXD_TRACE .*?fixed (\d+) tightened (\d+)", err)
    fired += len(tr); f = sum(int(a) for a, _ in tr); fixed += f; tight += sum(int(b) for _, b in tr); probs_fix += f > 0
    good = es == os_ and (es != "optimal" or abs(eo - oo) <= 1e-6 * (1 + abs(eo)))
    if not good or "panicked" in err:
        bad += 1
        if bad <= 10: print("seed", seed, "全列挙", es, eo, "当方", os_, oo, "panic" if "panicked" in err else "")
print(f"状態 {stat}; 証明が回った {fired} 回、固定 {fixed} 本・締め {tight} 本、固定の出た問題 {probs_fix}")
print(f"誤り {bad} / {A.n} ({time.time() - t0:.1f} 秒)")
sys.exit(1 if bad else 0)
