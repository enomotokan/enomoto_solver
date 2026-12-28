"""MIPLIB ベンチマーク 240 問の LP 緩和 (整数の印を外したもの) を、同じ台で 1 本ずつ交互に解く。python3 lp240.py <出力.jsonl> <python/ の写し> <作業の置き場> <秒> <この走りの秒の枠> [問題…]
腕 (どれも 1T): def = 当方の既定 (auto、1T では二段解法)、xo = lp_solver="ipm_crossover"、xt = xo + ENOMOTO_XO_PUSH_TRIAL=1 (xo の後で、試しが始まると数えた問題だけ)、hi = HiGHS の既定。
秒は求解の呼び出しだけ (読み込みを除く)。ev は当方の節目の時刻。問題ごとに腕の順を回す。済んだ組は飛ばし、枠を過ぎたら次の問題を始めない。"""
import atexit, json, os, signal, subprocess, sys, time
from pathlib import Path
H = Path(__file__).resolve().parent; R = H.parents[1]; out = Path(sys.argv[1]); PY = sys.argv[2]; W = Path(sys.argv[3]); W.mkdir(exist_ok=True); TL = sys.argv[4]; END = time.time() + float(sys.argv[5])
MARK = R / ".git/measuring"; MARK.write_text(f"pid {os.getpid()}\nwhat rootheavy lp240\n"); atexit.register(lambda: MARK.unlink(missing_ok=True)); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
REL = 'import sys, highspy\nh = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(sys.argv[1]); a = h.getLp(); a.integrality_ = []; h.passModel(a); h.writeModel(sys.argv[2])'
OURS = r'''
import sys, time, json, resource, enomoto_solver as e
from enomoto_solver import _core
M = e.Model(); M.readModel(sys.argv[1]); t = time.time(); s = M.solve(threads=1, time_limit=float(sys.argv[2]), lp_solver=sys.argv[3], log=False); t = time.time() - t
ev = []
try: ev = [(k, round(v, 2)) for k, v in e._core.last_solve_events()]
except Exception as x: ev = [("err " + repr(x)[:80], 0)]
print("RES " + json.dumps(dict(st=s.status, obj=s.objective, t=round(t, 3), ev=ev, rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024)))
'''
HI = r'''
import sys, time, json, resource, highspy
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("time_limit", float(sys.argv[2])); h.readModel(sys.argv[1]); t = time.time(); h.run(); t = time.time() - t; i = h.getInfo()
st = h.modelStatusToString(h.getModelStatus())
print("RES " + json.dumps(dict(st=st, obj=i.objective_function_value, t=round(t, 3), it=[i.simplex_iteration_count, i.ipm_iteration_count, i.crossover_iteration_count], rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024)))
'''
TR = {r["p"] for f in ("c8.jsonl", "cnew.jsonl", "gap1.jsonl") if (H / f).exists() for r in map(json.loads, open(H / f)) if any("superbasics left after" in x for x in r["L"])}
done = {(r["p"], r["arm"]) for r in map(json.loads, open(out))} if out.exists() else set()
base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; base["OPENBLAS_NUM_THREADS"] = "1"; ours = dict(base, PYTHONPATH=PY); SRC = (Path(PY) / "HEAD").read_text().strip()
P = sys.argv[6:] or sorted(json.load(open(R / "analysis/rel240g_20261228/problems.json"))["all"], key=lambda p: (R / f".miplib_cache/{p}.mps").stat().st_size)
A0 = ["def", "xo", "hi"]
for i, p in enumerate(P):
    k = i % 3; arms = A0[k:] + A0[:k]
    if p in TR: arms.insert(arms.index("xo") + (i % 2), "xt")
    arms = [a for a in arms if (p, a) not in done]
    if not arms: continue
    if time.time() > END: print("枠の終わり", p, i, len(P)); break
    f = W / f"{p}.mps"; subprocess.run([sys.executable, "-c", REL, str(R / f".miplib_cache/{p}.mps"), str(f)], timeout=1200)
    for a in arms:
        c, e = ([sys.executable, "-c", HI, str(f), TL], base) if a == "hi" else ([sys.executable, "-c", OURS, str(f), TL, "auto" if a == "def" else "ipm_crossover"], dict(ours, **({"ENOMOTO_XO_PUSH_TRIAL": "1"} if a == "xt" else {})))
        t0 = time.time()
        try: q = subprocess.run(c, env=e, capture_output=True, text=True, errors="replace", timeout=float(TL) * 2 + 300); rc, so, se = q.returncode, q.stdout, q.stderr
        except subprocess.TimeoutExpired: rc, so, se = "timeout", "", ""
        r = dict(p=p, arm=a, tl=TL, rc=rc, wall=round(time.time() - t0, 1), src=SRC if a != "hi" else "highspy 1.16.1", at=time.strftime("%m-%d %H:%M"))
        j = so.find("RES "); r.update(json.loads(so[j + 4:].split("\n")[0]) if j >= 0 else dict(st="fail", err=se[-300:]))
        open(out, "a").write(json.dumps(r, ensure_ascii=False) + "\n"); print(p, a, r.get("st"), r.get("t"), r.get("obj"), flush=True)
    f.unlink(missing_ok=True)
else: print("全部済み")
