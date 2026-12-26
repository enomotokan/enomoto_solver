"""前処理の後の問題 (<問題>.pre3.mps) を前処理・再スタートなしで解かせ、木の最初のノードの LP (根のカット入り) を <問題>.cut.mps に取り出す。python3 cutlp.py 置き場所 作業木 問題"""
import glob, os, shutil, subprocess, sys
D, WT, p = sys.argv[1:4]; O = f"{D}/{p}.nodelp"; shutil.rmtree(O, ignore_errors=True)
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=WT + "/python", ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_NO_PRESOLVE="1", ENOMOTO_MIP_NO_RESTART="1", ENOMOTO_MIP_NODELP_DUMP=O, ENOMOTO_T_MIP_NODELP_DUMP_EVERY="1", ENOMOTO_T_MIP_NODELP_DUMP_MAX="1")
r = subprocess.run([sys.executable, WT + "/scripts/run_miplib_benchmark.py", "--worker-ours", f"{D}/{p}.pre3.mps", "--time-limit", "300", "--threads", "1"], env=env, cwd=WT, capture_output=True, text=True, timeout=900)
g = glob.glob(O + "/*.mps"); print(p, r.stdout.strip()[-400:] if not g else "", g, flush=True)
if g: shutil.move(g[0], f"{D}/{p}.cut.mps")
shutil.rmtree(O, ignore_errors=True)
