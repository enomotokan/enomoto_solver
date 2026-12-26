"""記憶の暴走の元を探す走: python3 mem_pre.py 問題 種 秒 res.jsonl 作業木 [印 ...] (印 `def` は既定)。
子の RSS を 0.1 秒ごとに見て、4 GB を越えたら自分の子だけを止める (状態 mem_cap)。最大の RSS (VmHWM) と秒を残す。直列、1T。
環境変数 CAP_GB で上限を、LOGD で stderr を残す所を替える (<問題>_1_a.log が def、_b.log がほか。hard_pre.py --logs で道筋を比べられる)。"""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
p, seed, tl, out, wt = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], Path(sys.argv[5])
CAP = int(float(os.environ.get("CAP_GB", "4")) * (1 << 20))  # kB
sys.path.insert(0, str(wt / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
mps = rb.fetch(p, MAIN / ".miplib_cache")
for mark in sys.argv[6:]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(wt / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=seed, ENOMOTO_MIP_THREADS="1")
    if mark != "def": env["ENOMOTO_MIP_NOCONST"] = mark; env.update(kv.split("=", 1) for kv in os.environ.get("XENV", "").split())  # ほかの印
    with tempfile.TemporaryFile("w+") as fo, tempfile.TemporaryFile("w+") as fe:
        t0 = time.time(); hwm = 0; cap = False
        pr = subprocess.Popen([sys.executable, str(wt / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", tl, "--threads", "1"], env=env, stdout=fo, stderr=fe, cwd="/")
        while pr.poll() is None:
            try:
                st = dict(l.split(":", 1) for l in open(f"/proc/{pr.pid}/status") if l.startswith("Vm"))
                hwm = max(hwm, int(st["VmHWM"].split()[0]))
            except (OSError, KeyError): pass
            if hwm > CAP or time.time() - t0 > float(tl) * 1.5 + 60: cap = True; pr.kill(); pr.wait(); break
            time.sleep(0.1)
        fo.seek(0); fe.seek(0); res = next((json.loads(l) for l in reversed(fo.read().splitlines()) if l.startswith("{")), {})
        err = fe.read(); last = ([l for l in err.splitlines() if l.strip()] or [""])[-1][:160]
    if os.environ.get("LOGD"): Path(os.environ["LOGD"], f"{p}_1_{'a' if mark == 'def' else 'b'}.log").write_text(json.dumps(res) + "\n" + err)
    st = ("mem_cap" if hwm > CAP else "timeout") if cap else res.get("status", f"crash {pr.returncode}")
    r = {"problem": p, "seed": int(seed), "mark": mark, "status": st, "time": res.get("time"), "nodes": res.get("nodes"), "objective": res.get("objective"), "wall": round(time.time() - t0, 1), "hwm_mb": hwm // 1024, "last": last}
    open(out, "a").write(json.dumps(r, ensure_ascii=False) + "\n"); print(r, flush=True)
