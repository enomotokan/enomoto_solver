"""既知の解との照合: python3 point.py <MPS の置き場> <解の置き場> <並列> <文字> → point.txt
解 (miplib.zib.de の 1 番の .sol.gz。無ければ落とす) を列の順に並べ、読んだままの問題に手だけをかけて (`ENOMOTO_MIP_FORMUP_CHECK_INPUT`)、足す行・置き換えた問題を破らないかを見る"""
import glob, gzip, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
D = os.path.dirname(os.path.abspath(__file__)); W = os.path.dirname(os.path.dirname(D)); M, L, par, let = sys.argv[1:5]; M = os.path.abspath(M); L = os.path.abspath(L); os.makedirs(L, exist_ok=True)
RUN = "import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); import run_miplib_benchmark as r; from enomoto_solver import benchmark_highs as bh; r._read_our_model_compat(bh, Path(sys.argv[2]))[0].solve(None, False, 60.0, None, None, 1)"
def names(f):
    o, s, sec = [], set(), None
    for l in gzip.open(f, "rt", errors="replace"):
        if l[:1] not in " \t": sec = l.split()[0] if l.split() else sec; continue
        if sec == "COLUMNS" and "'MARKER'" not in l:
            c = l.split(None, 1)
            if c and c[0] not in s: s.add(c[0]); o.append(c[0])
        elif o and sec != "COLUMNS": break
    return o
def one(f):
    p = os.path.basename(f)[:-7]; t = f"{L}/{p}.txt"
    if not os.path.exists(t):
        z = b""
        for k in range(1, 5):
            z = subprocess.run(["curl", "-sfL", "-m", "60", "--retry", "2", f"https://miplib.zib.de/downloads/solutions/{p}/{k}/{p}.sol.gz"], capture_output=True).stdout
            if z[:2] == b"\x1f\x8b": break
        if z[:2] != b"\x1f\x8b": return p, "解なし"
        v = {a[0]: a[1] for a in (l.split() for l in gzip.decompress(z).decode(errors="replace").splitlines()) if len(a) >= 2 and a[0][0] not in "=#"}
        open(t, "w").write("\n".join(v.get(c, "0") for c in names(f)))
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(ENOMOTO_MIP_REORDER="0", ENOMOTO_MIP_FORMUP=let, ENOMOTO_MIP_FORMUP_CHECK_INPUT=t, OPENBLAS_NUM_THREADS="1")
    q = subprocess.run([sys.executable, "-c", RUN, W + "/scripts", f], env=env, capture_output=True, text=True, errors="replace", cwd="/")
    m = re.search(r"FORMUP_INPUT: (.*)", q.stderr + q.stdout); return p, m[1] if m else f"出力なし rc {q.returncode} {q.stderr[-200:]!r}"
if __name__ == "__main__":
    F = sorted(glob.glob(M + "/*.mps.gz"), key=os.path.getsize)
    with ThreadPoolExecutor(int(par)) as ex: R = list(ex.map(one, F))
    open(f"{D}/point_{let}.txt", "w").write("\n".join(f"{p} {t}" for p, t in sorted(R)) + "\n")
    g = lambda k, t: float(re.search(k, t)[1]); N = [(p, t) for p, t in R if "同じ true" in t and g("元の破れ (\\S+)", t) <= 1e-5]; H = [(p, t) for p, t in N if "置き換え true" in t or "足す行 0 " not in t]
    B = [(p, t) for p, t in N if max(g("(?:true|false) 破れ (\\S+)", t), g("足す行 \\d+ 破れ (\\S+)", t)) > 1e-5]
    print(f"{let}: 問題 {len(R)} 照らせた {len(N)} 当たり {len(H)} 破れ {len(B)}"); [print("破れ", *b) for b in B]; print("照らせず", [(p, t[:60]) for p, t in R if (p, t) not in N])
