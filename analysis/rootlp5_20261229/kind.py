"""FTRAN の種類別の計測: python3 kind.py <当方の版> <LP の置き場 (整数の印なし)> <秒> <標本の間隔> [問題,…] [腕,…]
腕: k = 当方 (ENOMOTO_DIAG_FTRANKIND と屑の数え)、h = HiGHS (hsanal.py)。どちらも LP の前処理は k がつき・h がなし。1T・直列、出力は logs/<問題>_kind_<腕>.log.gz。計測中の印を置く"""
import atexit, gzip, os, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; R = D.parents[1]; V, L, TL, K = sys.argv[1:5]
P = sys.argv[5].split(",") if len(sys.argv) > 5 else ["ns1760995", "ns1644855", "savsched1", "neos-2075418-temuka"]; A = sys.argv[6].split(",") if len(sys.argv) > 6 else ["k", "h"]
M = R / ".git/measuring"
if M.exists(): sys.exit("ほかの計測中")
M.write_text(f"pid {os.getpid()}\nwhat rootlp5 kind\n"); atexit.register(lambda: M.unlink(missing_ok=True)); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
b = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1")
for p in P:
    for a in A:
        f = f"{L}/{p}.mps"
        c, e = ([sys.executable, str(R / "analysis/rootlp_20261224/lpours.py"), f, TL, "simplex"], b | dict(PYTHONPATH=V + "/python", ENOMOTO_PROF_PHASES_EXT="1", ENOMOTO_DEBUG_EXT_ITERS="1", ENOMOTO_DIAG_FTRANKIND=K, ENOMOTO_DEBUG_LU_TINYCNT="1")) if a == "k" else ([sys.executable, str(D / "hsanal.py"), f, TL], b)
        t0 = time.time(); r = subprocess.run(c, env=e, cwd=V, capture_output=True, text=True, errors="replace")
        gzip.open(D / f"logs/{p}_kind_{a}.log.gz", "wt").write(r.stdout + r.stderr); print(p, a, r.returncode, round(time.time() - t0, 1), flush=True)
        for l in (r.stdout + r.stderr).split("\n"):
            if l.startswith(("FTRANKIND", "ITERS", "DEBUG_EXT: main_loop", '{"status', "FTRAN", "BTRAN e_p")) or "ftran " in l or "ft_update" in l or "density of result" in l or ("SimplexInner-time" in l and any(x in l for x in ("FTRAN", "UPDATE_FACTOR", "INVERT", "BTRAN"))): print("  ", l.strip()[:170], flush=True)
