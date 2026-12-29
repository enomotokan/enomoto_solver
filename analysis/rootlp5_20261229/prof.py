"""根の LP が重い 5 問を当方の単体で、段ごとの秒の印を入れて 1T・直列で解く: python3 prof.py <当方の版> <LP の置き場 (整数の印なし)> <秒> [問題,…]
印のぶん lp5.py の os より少し遅い。出力は logs/<問題>_prof.log.gz、反復の途中の行を除いた残りを画面へ。計測中の印を置く"""
import atexit, gzip, os, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; R = D.parents[1]; V, L, TL = sys.argv[1:4]; P = sys.argv[4].split(",") if len(sys.argv) > 4 else ["ns1760995", "ns1644855", "neos-2075418-temuka", "savsched1", "supportcase19"]
M = R / ".git/measuring"
if M.exists(): sys.exit("ほかの計測中")
M.write_text(f"pid {os.getpid()}\nwhat rootlp5 prof\n"); atexit.register(lambda: M.unlink(missing_ok=True)); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=V + "/python", ENOMOTO_PROF_PHASES_EXT="1", ENOMOTO_DEBUG_EXT_ITERS="1")
for p in P:
    q = subprocess.Popen([sys.executable, str(R / "analysis/rootlp_20261224/lpours.py"), f"{L}/{p}.mps", TL, "simplex"], env=e, cwd=V, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace"); t0 = time.time()
    with gzip.open(D / f"logs/{p}_prof.log.gz", "wt") as g:
        for l in q.stdout: g.write(f"{time.time() - t0:8.2f} {l}")
    print(p, q.wait(), round(time.time() - t0, 1), flush=True)
