"""種を替えた計測 (1T、同じ (問題, 種) の 2 つの腕は続けて直列): python3 seeds.py <版> <列の数> <種,...> <問題,...> [スレッド] [腕,...]"""
import subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; V, W, SD, PS = sys.argv[1:5]; T = sys.argv[5] if len(sys.argv) > 5 else "1"; A = (sys.argv[6] if len(sys.argv) > 6 else "def,pge").split(",")
E = {"def": "pg", "pge": "pge", "pgd": "pgd"}
def job(x):
    i, (p, s) = x
    for a in (A if i % 2 == 0 else A[::-1]): print(subprocess.run([sys.executable, str(D / "run.py"), V, p, T, s, "300", "ours", a, "ENOMOTO_MIP_PREGD=" + E[a]], capture_output=True, text=True).stdout, end="", flush=True)
with ThreadPoolExecutor(int(W)) as ex: list(ex.map(job, enumerate((p, s) for s in SD.split(",") for p in PS.split(","))))
