"""時間の上限なしで解き終わるかの確かめ (値を外すと止めるものがなくなっていないか): python3 notl.py <作業木> <スレッド数> [NOCONST の値]。
問題は removeC_20261224/default/notl_t1.txt の 16 問。1 問 1800 秒で外から止める (止まったら「止まらない」と出す)。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; W = Path(sys.argv[1]); T = sys.argv[2]
C = "import sys,json\nfrom pathlib import Path\nsys.path.insert(0,sys.argv[1]+'/scripts')\nfrom run_mittelmann_benchmark import _read_our_model_compat as rd\nfrom enomoto_solver import benchmark_highs as bh\no=rd(bh,Path(sys.argv[2]))[0].solve(threads=int(sys.argv[3])); print(json.dumps([o['status'],o.get('objective')]))"
e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(W / "python"), ENOMOTO_MIP_THREADS=T)
if len(sys.argv) > 3: e["ENOMOTO_MIP_NOCONST"] = sys.argv[3]
e.update(kv.split("=", 1) for kv in os.environ.get("XENV", "").split())  # ほかの印 (空白区切りの 名=値)
for l in open(D.parent / "removeC_20261224/default/notl_t1.txt"):
    p, st, ob = l.split()[:3]; t = time.time()
    try:
        q = subprocess.run([sys.executable, "-c", C, str(W), str(D.parents[1] / ".miplib_cache" / (p + ".mps")), T], env=e, capture_output=True, text=True, cwd="/", timeout=1800)
        s, o = json.loads(q.stdout.strip().splitlines()[-1]) if q.returncode == 0 else ("crash " + q.stderr[-200:], None)
    except subprocess.TimeoutExpired: s, o = "止まらない", None
    ok = s == st and o is not None and abs(o - float(ob)) <= 1e-6 * max(1, abs(float(ob)))
    print(p, s, o, round(time.time() - t, 1), "" if ok else "違う", flush=True)
