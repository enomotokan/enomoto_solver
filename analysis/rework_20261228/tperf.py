"""perf (cpu-clock) を時刻・スレッドの名前つきで採り、関数の割合を (a) スレッドごと (b) 走を 5 等分した時間ごとに出す。
python3 tperf.py run <版の python/> <出力の場所> <秒> <スレッド数> <同時に回す本数> <問題,..>
python3 tperf.py thr <出力の場所> <スレッドの名前> [行数]   … そのスレッドの中の割合 (問題の平均の順)
python3 tperf.py time <出力の場所> [行数]                  … 5 等分した時間ごとの割合 (4 番目までと比べた増えの順)"""
import collections, glob, gzip, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
R = "/home/user/enomoto_solver"; PERF = sorted(glob.glob("/usr/lib/linux-tools/*/perf"))[-1]
def one(x):
    p, (P, O, TL, T) = x; f = f"{O}/{p}"
    if os.path.exists(f + ".gz"): return
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(OPENBLAS_NUM_THREADS="1", PYTHONHASHSEED="0", PYTHONPATH=P, ENOMOTO_T_MIP_SEED="1")
    r = subprocess.run([PERF, "record", "-q", "-F", "199", "-o", f + ".data", "--", sys.executable, f"{R}/scripts/run_miplib_benchmark.py", "--worker-ours", f"{R}/.miplib_cache/{p}.mps", "--time-limit", TL, "--threads", T], env=env, capture_output=True, text=True, cwd="/")
    o = subprocess.run([PERF, "script", "-F", "comm,tid,time,ip,sym", "-i", f + ".data"], capture_output=True, text=True).stdout
    with gzip.open(f + ".gz", "wt") as g: g.write(o)
    os.remove(f + ".data"); d = next((l for l in reversed(r.stdout.splitlines()) if l.startswith("{")), "{}"); open(f + ".json", "w").write(d); print(p, d[:110], flush=True)
def load(f):
    for l in gzip.open(f, "rt"):
        m = re.match(r"\s*(.*?)\s+(\d+)\s+(\d+\.\d+):\s*[0-9a-f]+\s*(.*)$", l)
        if m: yield m[1], int(m[2]), float(m[3]), m[4].strip() or "?"
def short(s):  # v0 マングル名から、識別子 (長さ + 名前) だけを並べる
    if not s.startswith("_R"): return s[:60]
    out, i = [], 2
    while i < len(s):
        m = re.compile(r"(\d+)_?").match(s, i)
        if not m: i += 1; continue
        n = int(m[1]); w = s[m.end():m.end() + n]
        if n and len(w) == n and re.match(r"[A-Za-z_]", w): out.append(w); i = m.end() + n
        else: i = m.end()
    out = [w for w in out if w not in ("_core", "core", "mip", "alloc", "std")]
    return "::".join(out[:4])[:70] + ("{closure}" if "NC" in s[:12] else "")
A = sys.argv
if A[1] == "run":
    os.makedirs(A[3], exist_ok=True)
    with ThreadPoolExecutor(int(A[6])) as ex: list(ex.map(one, [(p, (A[2], A[3], A[4], A[5])) for p in A[7].split(",")]))
    print("TPERFDONE")
elif A[1] == "thr":
    N = int(A[4]) if len(A) > 4 else 40; D = {}; tot = {}
    for f in sorted(glob.glob(A[2] + "/*.gz")):
        c = collections.Counter(); al = collections.Counter()
        for th, _, _, s in load(f):
            al[th] += 1
            if th == A[3]: c[short(s)] += 1
        p = os.path.basename(f)[:-3]; D[p] = c; tot[p] = al; print("<!--", p, dict(al.most_common(8)), "-->")
    P = [p for p in D if sum(D[p].values()) >= 200]; av = collections.Counter()
    for p in P:
        for s, n in D[p].items(): av[s] += 100 * n / sum(D[p].values()) / len(P)
    print("| 関数 | 平均 % | " + " | ".join(P) + " |\n|---|---:|" + "---:|" * len(P))
    for s, a in av.most_common(N): print(f"| `{s}` | {a:.1f} | " + " | ".join(f"{100*D[p][s]/sum(D[p].values()):.1f}" for p in P) + " |")
else:
    N = int(A[3]) if len(A) > 3 else 25
    for f in sorted(glob.glob(A[2] + "/*.gz")):
        L = list(load(f)); t0, t1 = L[0][2], L[-1][2]; C = [collections.Counter() for _ in range(5)]
        for _, _, t, s in L: C[min(4, int(5 * (t - t0) / (t1 - t0 + 1e-9)))][short(s)] += 1
        n = [sum(c.values()) or 1 for c in C]; sh = {s: [100 * c[s] / m for c, m in zip(C, n)] for s in set().union(*C)}
        print(f"\n### {os.path.basename(f)[:-3]} ({t1-t0:.0f} 秒)\n\n| 関数 | 1 | 2 | 3 | 4 | 5 | 5−2 |\n|---|---:|---:|---:|---:|---:|---:|")
        for s, v in sorted(sh.items(), key=lambda t: t[1][1] - t[1][4])[:N]: print(f"| `{s}` | " + " | ".join(f"{x:.1f}" for x in v) + f" | {v[4]-v[1]:+.1f} |")
