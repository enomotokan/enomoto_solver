"""ipm_crossover 明示の、押し出しの上限なし (full) と今の動き (cur = ENOMOTO_XO_EXPLICIT_FULL=0) の比べ:
python3 xofull.py <出力.jsonl> <python/ の写し> <作業の置き場> <スレッド数> <同時の問題数> <秒の上限> [問題…]  (同じ問題の 2 腕は続けて直列、問題ごとに順を替える。済みは飛ばす)"""
import atexit, json, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
H = Path(__file__).resolve().parent; R = H.parents[1]; out = Path(sys.argv[1]); W = Path(sys.argv[3]); W.mkdir(exist_ok=True); T = int(sys.argv[4]); TL = float(sys.argv[6])
MARK = R / ".git/measuring"; MARK.write_text(f"pid {os.getpid()}\nwhat rootheavy xofull\n"); atexit.register(lambda: MARK.unlink(missing_ok=True))
REL = 'import sys, highspy\nh = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(sys.argv[1]); a = h.getLp(); a.integrality_ = []; h.passModel(a); h.writeModel(sys.argv[2])'
C = 'import sys, time, json, enomoto_solver as e\nM = e.Model(); M.readModel(sys.argv[1]); t = time.time(); s = M.solve(threads=int(sys.argv[2]), time_limit=float(sys.argv[3]), lp_solver="ipm_crossover", log=True); t = time.time() - t\nprint("\\nRES " + json.dumps(dict(st=s.status, obj=s.objective, t=round(t, 2), ev=[(k, round(v, 2)) for k, v in e._core.last_solve_events()])))'
P = sys.argv[7:] or ["cryptanalysiskb128n5obj14", "cryptanalysiskb128n5obj16", "neos-1354092", "chromaticindex512-7", "neos-4300652-rahue", "neos-4722843-widden", "physiciansched6-2", "neos-3988577-wolgan", "neos-4532248-waihi", "buildingenergy", "chromaticindex1024-7", "gfd-schedulen180f7d50m30k18", "neos-631710", "stormG2_1000", "neos-5251015", "graph40-40", "savsched1", "ns1687037", "datt256", "woodlands09"]
done = {(r["p"], r["T"], r["arm"]) for r in map(json.loads, open(out))} if out.exists() else set(); lk = threading.Lock()
def one(ip):
    i, p = ip; arms = [a for a in (("cur", "full") if i % 2 == 0 else ("full", "cur")) if (p, T, a) not in done]
    if not arms: return
    f = W / f"{p}.mps"; src = R / f".miplib_cache/{p}.mps"; d = W.parent / "mittlp"
    if (d / f"{p}.mps.bz2").exists(): subprocess.run(f"bzcat '{d}/{p}.mps.bz2' > '{f}'", shell=True, check=True)
    elif (d / f"{p}.bz2").exists(): subprocess.run(["bash", "-c", f"bzcat '{d}/{p}.bz2' > '{f}.e' && '{d}/emps' '{f}.e' > '{f}'; rm -f '{f}.e'"], check=True)
    else: subprocess.run([sys.executable, "-c", REL, str(src), str(f)], check=True)
    for a in arms:
        e = {x: v for x, v in os.environ.items() if not x.startswith("ENOMOTO_")}; e.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=sys.argv[2], ENOMOTO_DEBUG_CROSSOVER="1")
        if a == "cur": e["ENOMOTO_XO_EXPLICIT_FULL"] = "0"
        q = subprocess.run([sys.executable, "-c", C, str(f), str(T), str(TL)], env=e, capture_output=True, text=True, errors="replace")
        j = q.stdout.find("RES "); r = dict(p=p, T=T, arm=a, tl=TL, rc=q.returncode, at=time.strftime("%m-%d %H:%M"), log=[x for x in q.stdout.splitlines() if "instead" in x], L=[x[:200] for x in q.stderr.splitlines() if re.search(r"ipm status|giving up|leftover|megiddo (pivots|work)|cleanup status", x)])
        r.update(json.loads(q.stdout[j + 4:].split("\n")[0]) if j >= 0 else dict(st="fail", err=q.stderr[-300:]))
        with lk: open(out, "a").write(json.dumps(r, ensure_ascii=False) + "\n"); print(p, T, a, r["st"], r.get("t"), r.get("obj"), r["log"], flush=True)
    f.unlink()
with ThreadPoolExecutor(int(sys.argv[5])) as ex: list(ex.map(one, enumerate(P)))
