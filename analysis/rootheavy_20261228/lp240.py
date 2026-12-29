"""MIPLIB ベンチマーク 240 問の LP 緩和 (整数の印を外したもの) を、同じ台で 1 本ずつ交互に解く。python3 lp240.py <出力.jsonl> <python/ の写し> <作業の置き場> <秒> <この走りの秒の枠> [問題…]
腕 (どれも 1T): def = 当方の既定 (auto、1T では二段解法)、xo = lp_solver="ipm_crossover"、xt = xo + ENOMOTO_XO_PUSH_TRIAL=1 (xo の後で、試しが始まると数えた問題だけ)、hi = HiGHS の既定。
al = 当方の既定 + ENOMOTO_LP_ALT1T=1 (1T の交互)。ENOMOTO_DEBUG_RACE の行を alt に入れる (LP240_ARMS=def,al で選ぶ)。
alb = al + ENOMOTO_IPM_NORMAL_LB2=1、alb66 = alb + ENOMOTO_T_LP_ALT_ITERS=66 (二段解法だけで進む長さを 2 倍に)。
LP240_PERM=<種> なら行と列を並べ替えてから解く。
4T の腕 (環境変数 LP240_ARMS=def4,hi4 で選ぶ): def4 = 当方の既定の auto (二段解法と内点法 + クロスオーバーの同時実行)、hi4 = HiGHS の既定で threads=4。
xo は ENOMOTO_XO_EXPLICIT_FULL の後の版 (src の欄に +xofull か 2026-12-29 以後の版) では、押し出しを最後まで続ける。
秒は求解の呼び出しだけ (読み込みを除く)。ev は当方の節目の時刻。問題ごとに腕の順を回す。済んだ組は飛ばし、枠を過ぎたら次の問題を始めない。"""
import atexit, json, os, signal, subprocess, sys, time
from pathlib import Path
H = Path(__file__).resolve().parent; R = H.parents[1]; out = Path(sys.argv[1]); PY = sys.argv[2]; W = Path(sys.argv[3]); W.mkdir(exist_ok=True); TL = sys.argv[4]; END = time.time() + float(sys.argv[5])
MARK = R / ".git/measuring"; MARK.write_text(f"pid {os.getpid()}\nwhat rootheavy lp240\n"); atexit.register(lambda: MARK.unlink(missing_ok=True)); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
REL = 'import sys, highspy\nh = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(sys.argv[1]); a = h.getLp(); a.integrality_ = []; h.passModel(a); h.writeModel(sys.argv[2])'
OURS = r'''
import sys, time, json, resource, enomoto_solver as e
from enomoto_solver import _core
M = e.Model(); M.readModel(sys.argv[1]); t = time.time(); s = M.solve(threads=int(sys.argv[4]), time_limit=float(sys.argv[2]), lp_solver=sys.argv[3], log=False); t = time.time() - t
ev = []
try: ev = [(k, round(v, 2)) for k, v in e._core.last_solve_events()]
except Exception as x: ev = [("err " + repr(x)[:80], 0)]
print("RES " + json.dumps(dict(st=s.status, obj=s.objective, t=round(t, 3), ev=ev, rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024)))
'''
HI = r'''
import sys, time, json, resource, highspy
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", int(sys.argv[3])); h.setOptionValue("time_limit", float(sys.argv[2])); h.readModel(sys.argv[1]); t = time.time(); h.run(); t = time.time() - t; i = h.getInfo()
st = h.modelStatusToString(h.getModelStatus())
print("RES " + json.dumps(dict(st=st, obj=i.objective_function_value, t=round(t, 3), it=[i.simplex_iteration_count, i.ipm_iteration_count, i.crossover_iteration_count], rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024)))
'''
TR = {r["p"] for f in ("c8.jsonl", "cnew.jsonl", "gap1.jsonl") if (H / f).exists() for r in map(json.loads, open(H / f)) if any("superbasics left after" in x for x in r["L"])}
done = {(r["p"], r["arm"]) for r in map(json.loads, open(out))} if out.exists() else set()
base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; base["OPENBLAS_NUM_THREADS"] = "1"; ours = dict(base, PYTHONPATH=PY); SRC = (Path(PY) / "HEAD").read_text().strip()
P = sys.argv[6:] or sorted(json.load(open(R / "analysis/rel240g_20261228/problems.json"))["all"], key=lambda p: (R / f".miplib_cache/{p}.mps").stat().st_size)
AL = {"alb": {"ENOMOTO_IPM_NORMAL_LB2": "1"}, "alb66": {"ENOMOTO_IPM_NORMAL_LB2": "1", "ENOMOTO_T_LP_ALT_ITERS": "66"}}
PM = os.environ.get("LP240_PERM", "")
A0 = os.environ.get("LP240_ARMS", "def,xo,hi").split(",")
for i, p in enumerate(P):
    k = i % len(A0); arms = A0[k:] + A0[:k]
    if p in TR and "xo" in arms: arms.insert(arms.index("xo") + (i % 2), "xt")
    arms = [a for a in arms if (p, a) not in done]
    if not arms: continue
    if time.time() > END: print("枠の終わり", p, i, len(P)); break
    f = W / f"{p}.mps"; subprocess.run([sys.executable, "-c", REL, str(R / f".miplib_cache/{p}.mps"), str(f)], timeout=1200)
    if PM: g = f.with_suffix(".o"); f.rename(g); subprocess.run([sys.executable, str(R / "analysis/frac_20261226/permute_mps.py"), str(g), str(f), PM], timeout=1200); g.unlink()
    for a in arms:
        T = "4" if a.endswith("4") else "1"
        c, e = ([sys.executable, "-c", HI, str(f), TL, T], base) if a.startswith("hi") else ([sys.executable, "-c", OURS, str(f), TL, "auto" if a.startswith(("def", "al")) else "ipm_crossover", T], dict(ours, **({"ENOMOTO_XO_PUSH_TRIAL": "1"} if a == "xt" else {"ENOMOTO_LP_ALT1T": "1", "ENOMOTO_DEBUG_RACE": "1", **AL.get(a, {})} if a.startswith("al") else {})))
        t0 = time.time()
        try: q = subprocess.run(c, env=e, capture_output=True, text=True, errors="replace", timeout=float(TL) * 2 + 300); rc, so, se = q.returncode, q.stdout, q.stderr
        except subprocess.TimeoutExpired: rc, so, se = "timeout", "", ""
        r = dict(p=p, arm=a, perm=PM, tl=TL, rc=rc, wall=round(time.time() - t0, 1), src=SRC if not a.startswith("hi") else "highspy 1.16.1", at=time.strftime("%m-%d %H:%M"))
        j = so.find("RES "); r.update(json.loads(so[j + 4:].split("\n")[0]) if j >= 0 else dict(st="fail", err=se[-300:]))
        if a.startswith("al"): r["alt"] = [x[7:] for x in se.splitlines() if x.startswith("ALT1T: ")][-5:]
        open(out, "a").write(json.dumps(r, ensure_ascii=False) + "\n"); print(p, a, r.get("st"), r.get("t"), r.get("obj"), flush=True)
    f.unlink(missing_ok=True)
else: print("全部済み")
