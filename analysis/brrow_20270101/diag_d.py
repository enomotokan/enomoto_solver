"""D の候補の抜けの診断 (根の近くだけ): python diag_d.py 秒 問題…。BRD = 全部の小数の整数列から作った離接 (深さの順 25 本。frac・max・range・rank が外れる条件)、
BRS = 点数の付いた候補 (上位 25 本と D の全部)、BRG = 強分枝の結果 (節・種類・長さ・観測・値・予測・伸び 2 つ・打ち切り 2 つ・隙間)"""
import os, subprocess, sys, tempfile
from measure import CACHE, R, mark
mark("diag_d")
for p in sys.argv[2:]:
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_REL_GAP": "1e-4", "ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_BRROW": os.environ.get("ARM", "1esg"), "PYTHONPATH": str(R / "python")}
    with tempfile.TemporaryFile("w+") as f:
        subprocess.run([sys.executable, str(R / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(CACHE / f"{p}.mps"), "--time-limit", sys.argv[1], "--threads", "1"], env=e, stdout=subprocess.DEVNULL, stderr=f, cwd="/"); f.seek(0)
        T = f.read().splitlines()
    print(f"== {p}", *[l[:420] for l in T if l.startswith(("BRD ", "BRS "))], *[" ".join(l.split()[:13]) for l in T if l.startswith(("BRG 0 ", "BRG 1 "))], sep="\n", flush=True)
