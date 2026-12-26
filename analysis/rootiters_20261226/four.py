"""LP の MPS を当方 (TwoStageLp、冷えた始動) と HiGHS (前処理なし・あり) で解き、反復・秒・目的値を並べる (1 スレッド): python four.py <テストのバイナリ> <秒> <LP の MPS (拡張子なし)> ... 。環境変数 ENV="名=値 ..." は当方に渡す、ARMS=ours,hoff,hon"""
import json, os, re, subprocess, sys
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); b, tl = sys.argv[1:3]
e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(OPENBLAS_NUM_THREADS="1", LD_LIBRARY_PATH="/usr/local/lib")
for f in sys.argv[3:]:
    for a in os.environ.get("ARMS", "ours,hoff,hon").split(","):
        d = {"lp": os.path.basename(f), "arm": a, "env": os.environ.get("ENV", "") if a == "ours" else os.environ.get("HOPT", "")}
        if a == "ours":
            t = subprocess.run([b, "cut_lp_debug", "--ignored", "--nocapture"], env=dict(e, CUTLP=f, CUTLP_COLD="1", CUTLP_TIME=tl, **dict(x.split("=", 1) for x in os.environ.get("ENV", "").split())), capture_output=True, text=True); t = t.stdout + t.stderr
            m = re.search(r"n=(\d+) m=(\d+) nnz=(\d+)", t); d.update(n=int(m[1]), m=int(m[2]), nz=int(m[3])) if m else None
            m = re.search(r"status=(\w+)\S* iters=(\d+) time=([\d.]+)s(.*)", t)
            d.update(status=m[1], iters=int(m[2]), secs=float(m[3]), rest=m[4][:160]) if m else d.update(err=t[-300:])
        else:
            t = subprocess.run([sys.executable, "-I", f"{R}/analysis/rootlp_iter_20261211/hlp.py", f + ".mps", tl, "presolve=" + ("on" if a == "hon" else "off")] + os.environ.get("HOPT", "").split(), env=e, capture_output=True, text=True)
            d.update(json.loads(t.stdout.strip().splitlines()[-1])) if t.stdout.strip() else d.update(err=t.stderr[-300:])
        print(json.dumps(d), flush=True)
