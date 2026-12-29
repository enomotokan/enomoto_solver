"""TREEEDGE の誤答の確かめ: 小さい 0-1 の問題 (連続列なしの補助の整数列つき) を全列挙で求めた最適値・状態と突き合わせる。
使い方: python3 analysis/treeedge_20261229/fuzz_enum.py 問題数 [開始 seed] [--threads 1] [--env NAME=値,...]
問題ごとに fork した子で解く。60 秒で返らなければ「止まり」。最後の行が「誤り 0」なら通り。組が木で働いた問題の数も数える
(根や前処理の LCG が先に解いてしまうので、ENOMOTO_MIP_ROOTLCG=0 なども渡すと増える)。
形: 0-1 の列 17〜20 本。根で閉じないように市場分割の行 (全部の列の等式か、幅の狭い両側の行) を 1・2 本、前処理で組が見つかるように整数の補助列
s = Σ a x で結んだ行の対を混ぜる (組は 1 本の行からは出ない)。1 つの点 X0 を多くの行で満たし、実行可能な問題を多くする。"""
import argparse, json, os, random, re, select, signal, sys, tempfile, time
import numpy as np
from enomoto_solver import Model
inf = float("inf")
ap = argparse.ArgumentParser(); ap.add_argument("n", type=int); ap.add_argument("start", type=int, nargs="?", default=0)
ap.add_argument("--threads", type=int, default=1); ap.add_argument("--env", default="ENOMOTO_MIP_TREEEDGE=1")
A = ap.parse_args(); ENV = dict(t.split("=", 1) for t in A.env.split(",") if t)

def gen(seed):
    g = random.Random(seed); n = g.randint(17, 20); X0 = [g.randint(0, 1) for _ in range(n)]; lo = [0.0] * n; up = [1.0] * n; c = [float(g.randint(-30, 30)) for _ in range(n)]
    rows, rlo, rup, aux = [], [], [], []  # aux: (補助列, [(列, 係数)])
    def row(r, l, u): rows.append(r); rlo.append(float(l)); rup.append(float(u))
    val = lambda a: int(sum(v * X0[j] for j, v in a))
    big = g.choice([12, 20, 40])
    for _ in range(g.randint(1, 2)):  # 市場分割: 全部の列の等式か、幅の狭い両側の行 (根では閉じない)
        a = [(j, float(g.randint(1, big))) for j in range(n)]; v = val(a) if g.random() < 0.8 else sum(int(w) for _, w in a) // 2; w = g.choice([0, 0, 1])
        row(a, v - w, v + w)
    for _ in range(g.randint(2, 4)):  # 補助の整数列で結んだ行: Σ a x − s = 0、s + Σ b x <= r (組は 2 行を合わせて出る)
        S = g.sample(range(n), g.randint(2, 4)); s = len(lo); a = [(j, float(g.randint(1, 5))) for j in S]
        lo.append(0.0); up.append(sum(v for _, v in a)); c.append(0.0); aux.append((s, a)); row(a + [(s, -1.0)], 0, 0)
        for _ in range(g.randint(1, 3)):
            T = g.sample([j for j in range(n) if j not in S], g.randint(2, 4)); b = [(j, float(g.randint(1, 6))) for j in T]
            top = int(sum(v for _, v in a + b)); r = g.randint(top // 2, max(top // 2, top - 2))
            row([(s, 1.0)] + b, -inf, max(r, val(a + b)) if g.random() < 0.9 else r)
    return n, lo, up, c, rows, rlo, rup, aux

GRID = {}
def enum(p):
    n, lo, up, c, rows, rlo, rup, aux = p
    if n not in GRID: GRID[n] = ((np.arange(1 << n)[:, None] >> np.arange(n)) & 1).astype(float)
    G = GRID[n]; G = np.hstack([G] + [sum(v * G[:, j] for j, v in a)[:, None] for _, a in aux]); ok = np.ones(len(G), bool)
    for r, l, u in zip(rows, rlo, rup):
        t = sum(v * G[:, j] for j, v in r); ok &= (t >= l - 1e-9) & (t <= u + 1e-9)
    return ("optimal", float((G[ok] @ np.array(c)).min())) if ok.any() else ("infeasible", None)

def solve(p):
    n, lo, up, c, rows, rlo, rup, aux = p; M = Model(); x = [M.add_variable(int, lo[j], up[j]) for j in range(len(lo))]
    M.set_objective(sum(a * v for a, v in zip(c, x)))
    for r, l, u in zip(rows, rlo, rup):
        e = sum(b * x[j] for j, b in r)
        if l == u: M.add_constraint(e == l); continue
        if l > -inf: M.add_constraint(e >= l)
        if u < inf: M.add_constraint(e <= u)
    s = M.solve(mip_rel_gap=1e-9, threads=A.threads, log=False)
    return s.status, s.objective if s.status == "optimal" else None

def child(p):
    rd, wr = os.pipe(); ef = tempfile.TemporaryFile(); pid = os.fork()
    if pid == 0:
        try:
            os.setsid(); d = os.open("/dev/null", os.O_WRONLY); os.dup2(d, 1); os.dup2(ef.fileno(), 2); os.environ.update(ENOMOTO_MIP_LOG="1"); os.environ.update(ENV)
            os.write(wr, json.dumps(solve(p)).encode())
        finally:
            os._exit(0)
    os.close(wr); ok = select.select([rd], [], [], 60)[0]; b = os.read(rd, 999) if ok else b""; os.close(rd)
    if not ok: os.kill(pid, signal.SIGKILL)
    os.waitpid(pid, 0); ef.seek(0); err = ef.read().decode("utf-8", "replace")
    return (json.loads(b) if b else ["crash" if ok else "止まり", None]), err

bad = 0; t0 = time.time(); stat = {}; tree = used = 0; tot = np.zeros(4, int)
for seed in range(A.start, A.start + A.n):
    p = gen(seed); es, eo = enum(p); (os_, oo), err = child(p); stat[es] = stat.get(es, 0) + 1
    tr = re.findall(r"TREEEDGE: edges (\d+) .*? added (\d+) .*? tightened (\d+) conflicts (\d+)", err)
    tree += any(int(t[0]) for t in tr); v = np.array([[int(q) for q in t] for t in tr] or [[0] * 4]).sum(0); tot += v; used += v[1] > 0
    good = es == os_ and (es != "optimal" or abs(eo - oo) <= 1e-6 * (1 + abs(eo)))
    if not good or "panicked" in err:
        bad += 1
        if bad <= 10: print("seed", seed, "全列挙", es, eo, "当方", os_, oo, "panic" if "panicked" in err else "", flush=True)
print(f"状態 {stat}; 組を見た問題 {tree}、組が働いた問題 {used}、入れた組・締め・矛盾の合計 {tot[1:].tolist()}")
print(f"誤り {bad} / {A.n} ({time.time() - t0:.1f} 秒)")
sys.exit(1 if bad else 0)
