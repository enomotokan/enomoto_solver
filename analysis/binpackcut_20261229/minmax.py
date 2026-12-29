"""11 節: 根の下界 L を測り、U を決めて (a) 1mc・(b) 1mdc を回す。python3 minmax.py 並べる数 問題..."""
import math, re, subprocess, sys, concurrent.futures as cf
from pathlib import Path
from step import step
D = Path(__file__).resolve().parent
def run(*a): subprocess.run([sys.executable, "run.py", *a], cwd=D, check=True, stdout=subprocess.DEVNULL)
def one(n):
    run("mm_root", "1n", "1", "600", n)
    m = re.search(r"root loop end obj (\S+)", (D / f"mm_root/{n}.txt").read_text())
    if not m: return f"{n}: 根のループの後まで着かない"
    L = float(m[1]); s = step(n)[0]; s = float(s) if s else 0.0
    U = math.ceil(L / s - 1e-6) * s if s >= 1e-4 * abs(L) and s > 0 else L + 1e-4 * abs(L); r = f"{n}: L {L:.10g} 刻み {s:g} U {U:.10g}"
    for a in ("mc", "mdc"):
        run(f"mm_{a}", f"1{a}", "1", "600", n, f"ENOMOTO_T_MIP_PACKCUT_CUT={U!r}", "ENOMOTO_T_MIP_PACKCUT_LPCAP=10")
        t = (D / f"mm_{a}/{n}.txt").read_text(); q = re.search(r"round (\d+) Infeasible.* at ([\d.]+)", t); e = re.search(r"end obj (\S+) -> (\S+) rounds (\d+).*total ([\d.]+)", t); b = re.search(r"bins (\d+)", t)
        r += f" | {a}: " + (f"不能 {q[1]} ラウンド {q[2]} 秒" if q else f"届かず {float(e[2]):.10g} {e[3]} ラウンド {e[4]} 秒" if e else "箱なし") + f" (箱 {b and b[1]})"
    return r
with cf.ThreadPoolExecutor(int(sys.argv[1])) as ex:
    for r in ex.map(one, sys.argv[2:]): print(r, flush=True)
