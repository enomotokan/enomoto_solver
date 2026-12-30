"""path の比べの走り: python3 run.py 出力の置き場 並列の数 問題,... [点 a,b]。続きから (済んだ (問題, 点) は飛ばす)。
点ごとに別の回 (当方 1T・種 1・600 秒・節点 1)。診断が <置き場>/<問題>_<点>/ に <点><番号>.lp・.highs・.ours を書く。`a` は書けたら止めない (成分に分かれる問題のため) が、
90 秒 + 書き出しの後は待たない。PATHCMP_DRV = HiGHS の呼び手 (drv.cpp)。"""
import json, os, subprocess, sys, threading, time, queue
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[2]; sys.path.insert(0, str(WT / "scripts"))
W = '''import sys,time,json
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
m,_,_,_=bh._read_our_model(Path(sys.argv[1])); t=time.time(); r=m.solve(None,False,float(sys.argv[2]),None,1,1,False)
print("RESULT "+json.dumps({k:r.get(k) for k in ("status","objective","best_bound")}|{"time":time.time()-t}),flush=True)
'''
if __name__ == "__main__":
    import run_miplib_benchmark as rb
    OUT = Path(sys.argv[1]); NP = int(sys.argv[2]); pts = sys.argv[4].split(",") if len(sys.argv) > 4 else ["a", "b"]
    Q = queue.Queue(); lock = threading.Lock(); CA = WT / ".miplib_cache"
    for pt in pts:
        for p in sys.argv[3].split(","): Q.put((p, pt))
    def work():
        while True:
            try: p, pt = Q.get_nowait()
            except queue.Empty: return
            d = OUT / f"{p}_{pt}"
            if (d / "done.json").exists(): continue
            d.mkdir(parents=True, exist_ok=True)
            with lock: mps = rb.fetch(p, CA)
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=os.environ.get("PATHCMP_PY", str(WT / "python")), ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_PATHCMP=pt, ENOMOTO_MIP_PATHCMP_DIR=str(d), ENOMOTO_MIP_PATHCMP_CMD="timeout 400 " + os.environ["PATHCMP_DRV"])
            if os.environ.get("PATHCMP_LIGHT"): env["ENOMOTO_MIP_PATHCMP_LIGHT"] = "1"
            t = time.time(); log = open(d / "log", "wb")
            pr = subprocess.Popen([sys.executable, "-c", W, str(mps), "600"], env=env, stdout=log, stderr=subprocess.STDOUT)
            lim = 2400
            while pr.poll() is None and time.time() - t < lim:
                time.sleep(1)
                got = sorted(d.glob("*.ours"))
                if pt == "a" and got and time.time() - got[-1].stat().st_mtime > 90: break
            if pr.poll() is None: pr.kill(); pr.wait()
            r = next((json.loads(l[7:]) for l in open(d / "log", errors="replace") if l.startswith("RESULT ")), {"status": f"stop {pr.returncode}"})
            json.dump({**r, "wall": time.time() - t}, open(d / "done.json", "w"))
            print(p, pt, r["status"], f"{time.time()-t:.0f}s", len(list(d.glob('*.ours'))), flush=True)
    T = [threading.Thread(target=work) for _ in range(NP)]; [t.start() for t in T]; [t.join() for t in T]
