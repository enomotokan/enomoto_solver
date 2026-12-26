"""根の固定 (ACFIX=d・DUALSTACK など) の誤答の確かめ: HiGHS で求めた最適値のすぐ上を打ち切り値として渡し (解は渡さない)、当方に最適解を
見つけさせる。固定が最適解を切れば「解なし」か悪い値になって必ず表に出る (ふつうの fuzz では根の発見法が先に最適解を見つけてしまい、
固定が誤っていても答えに出ない。わざと緩めた版が捕まらないことで分かった)。
使い方: [ENOMOTO_...=...] python analysis/acfix_20261226/fuzz_cutoff.py 問題数 [開始seed]
環境変数は最初の読みで覚えられるので、問題ごとに fork した子で解く。ENOMOTO_MIP_LOG=1 で子のログから、試作が呼ばれた数・固定が増えた数を数える。
問題は 4 種: 多次元ナップサック・集合被覆・容量つき割り当て (退化)・固定費の輸送 (連続列つき)。"""
import json, os, random, re, sys, tempfile, time
from pathlib import Path
sp = Path(__file__).resolve().parents[2] / "scripts/mip_fuzz_vs_highs.py"
ns = {}; exec(compile(open(sp).read().split("N=int(sys.argv[1])")[0], str(sp), "exec"), ns)
highs, ours = ns["highs"], ns["ours"]
inf = float("inf")


def gen(seed):
    g = random.Random(seed); kind = seed % 4
    lo, up, c, it, rows, rlo, rup = [], [], [], [], [], [], []
    def col(l, u, cc, i=True): lo.append(l); up.append(u); c.append(cc); it.append(i); return len(lo) - 1
    def row(r, l, u): rows.append(r); rlo.append(l); rup.append(u)
    if kind == 0:  # 多次元ナップサック (一部は一般整数、下限は 0 とは限らない)
        n, m = g.randint(20, 40), g.randint(3, 7)
        for j in range(n):
            s = g.randint(-3, 3) if g.random() < 0.3 else 0
            col(float(s), float(s + (1 if g.random() < 0.7 else g.randint(2, 4))), 0.0)
        A = [[g.randint(5, 60) for _ in range(n)] for _ in range(m)]
        for j in range(n): c[j] = -float(sum(A[i][j] for i in range(m)) / m + g.randint(-6, 6))
        for i in range(m):
            b0 = sum(A[i][j] * lo[j] for j in range(n)); w = sum(A[i][j] * (up[j] - lo[j]) for j in range(n))
            row([(j, float(A[i][j])) for j in range(n)], -inf, float(b0 + int(w * g.uniform(0.3, 0.6))))
    elif kind == 1:  # 集合被覆・分割 (費用は同じ値が多く、退化しやすい)
        n, m = g.randint(30, 60), g.randint(15, 30)
        for j in range(n): col(0.0, 1.0, float(g.choice([1, 1, 2, 2, 3])))
        for i in range(m): row([(j, 1.0) for j in g.sample(range(n), g.randint(3, 7))], float(g.choice([1, 1, 1, 2])), inf)
    elif kind == 2:  # 容量つき割り当て
        a, b = g.randint(8, 14), g.randint(3, 4)
        x = [[col(0.0, 1.0, float(g.randint(5, 25))) for _ in range(b)] for _ in range(a)]
        w = [[g.randint(5, 25) for _ in range(b)] for _ in range(a)]
        for i in range(a): row([(x[i][k], 1.0) for k in range(b)], 1.0, 1.0)
        for k in range(b): row([(x[i][k], float(w[i][k])) for i in range(a)], -inf, float(int(sum(w[i][k] for i in range(a)) / b * g.uniform(0.85, 1.1))))
    else:  # 固定費の輸送
        a, b = g.randint(3, 5), g.randint(4, 7)
        d = [g.randint(3, 15) for _ in range(b)]; s = [int(sum(d) / a * g.uniform(1.1, 1.6)) + 1 for _ in range(a)]
        f = [[col(0.0, float(min(s[i], d[k])), float(g.randint(1, 5)), False) for k in range(b)] for i in range(a)]
        y = [[col(0.0, 1.0, float(g.randint(10, 40))) for k in range(b)] for i in range(a)]
        for i in range(a): row([(f[i][k], 1.0) for k in range(b)], -inf, float(s[i]))
        for k in range(b): row([(f[i][k], 1.0) for i in range(a)], float(d[k]), inf)
        for i in range(a):
            for k in range(b): row([(f[i][k], 1.0), (y[i][k], -float(min(s[i], d[k])))], -inf, 0.0)
    return lo, up, c, it, rows, rlo, rup


def child(lp, cut):
    """fork した子で解く。(状態, 目的値, ログ)"""
    rd, wr = os.pipe()
    with tempfile.TemporaryFile() as lf:
        pid = os.fork()
        if pid == 0:
            try:
                os.close(rd); os.dup2(lf.fileno(), 2); os.dup2(lf.fileno(), 1)
                os.environ["ENOMOTO_MIP_CUTOFF"] = repr(cut); os.environ["ENOMOTO_MIP_CUTOFF_USER_TREE"] = "1"
                s, o, _ = ours(lp); os.write(wr, json.dumps([s, o]).encode())
            finally:
                os._exit(0)
        os.close(wr); buf = b""
        while (b := os.read(rd, 65536)): buf += b
        os.close(rd); os.waitpid(pid, 0); lf.seek(0); log = lf.read().decode(errors="replace")
    return (*json.loads(buf), log) if buf else ("crash", None, log)


N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
bad = [0] * 4; cnt = [0] * 4; calls = [0] * 4; gain = [0] * 4; ac = [0] * 4; t0 = time.time(); shown = 0
for seed in range(start, start + N):
    lp = gen(seed); k = seed % 4; hs, ho = highs(lp)
    if hs != "Optimal": continue
    cnt[k] += 1
    s, o, log = child(lp, ho + 1e-3 * (1 + abs(ho)))
    ds = re.findall(r"DUALSTACK: LP .*newly fixed (\d+) -> (\d+)", log)
    calls[k] += bool(ds); gain[k] += any(int(b) > int(a) for a, b in ds); ac[k] += "ACFIX" in log
    if s != "optimal" or abs(o - ho) > 1e-6 * (1 + abs(ho)):
        bad[k] += 1; shown += 1
        if shown <= 10: print("seed", seed, "highs", ho, "ours", s, o, flush=True)
print("bad", sum(bad), "of", sum(cnt), "| 種類ごと bad", bad, "解いた", cnt, "試作が呼ばれた", calls, "固定が増えた", gain, "ACFIX の行", ac, "| time %.1f" % (time.time() - t0))
