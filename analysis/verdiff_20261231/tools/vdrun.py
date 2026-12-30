"""版の比べ: vdrun.py 1|2。組 1 = P58 (x1・q1、4T と 1T、120 秒)、組 2 = 乱数の 30 問 (4T の次に 1T、300 秒)。
元の版と今の版を同じ台で続けて回し、先に回す方を交互に替える。続きから回れる。STOP のファイルがあれば走の切れ目で止まる。結果は runs.jsonl。"""
import json, os, subprocess, sys, time
from pathlib import Path
V = Path("/home/user/vd"); W = Path("/home/user/enomoto_solver"); O = V / "runs.jsonl"; P20 = Path("/home/user/p20")
G = Path(subprocess.run(["git", "-C", str(W), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
if G.exists(): sys.exit("ほかの計測中")
G.write_text(f"pid {os.getpid()}\nwhat verdiff_20261231\n")
sys.path.insert(0, str(W / "scripts")); import run_miplib_benchmark as rb
done = {tuple(json.loads(l)[k] for k in ("set", "problem", "th", "ver")) for l in open(O)} if O.exists() else set()
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(ENOMOTO_T_MIP_SEED="1", OPENBLAS_NUM_THREADS="1")
def one(s, p, mps, th, tl, ver):
    if (s, p, th, ver) in done: return
    if (V / "STOP").exists(): G.unlink(); sys.exit("止めた")
    d = V / ("new" if ver == "new" else f"old{th}"); e = open(V / "err.txt", "w+"); t = time.time()
    pr = subprocess.Popen([sys.executable, str(W / "analysis/verdiff_20261231/tools/w.py"), str(d), str(mps), str(tl), str(th)], cwd="/", env=env, stdout=subprocess.PIPE, stderr=e, text=True)
    try: out = pr.communicate(timeout=tl + 300)[0]; r = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except subprocess.TimeoutExpired: pr.kill(); pr.communicate(); r = dict(status="killed", time=time.time() - t)
    except (IndexError, ValueError): e.seek(0); r = dict(status="crash", rc=pr.returncode, err=e.read()[-300:], time=time.time() - t)
    r = dict(set=s, problem=p, th=th, ver=ver, tl=tl, **r, wall=round(time.time() - t, 1), at=time.strftime("%m-%d %H:%M:%S")); open(O, "a").write(json.dumps(r, ensure_ascii=False) + "\n")
k = 0
def pair(*a):
    global k
    for v in (("old", "new") if k % 2 == 0 else ("new", "old")): one(*a, v)
    k += 1
if sys.argv[1] == "1":
    for i, p in enumerate(open(P20 / "p58.txt").read().split()):
        for j, (th, q) in enumerate([(4, "x1"), (1, "x1"), (4, "q1"), (1, "q1")]):
            k = i + (j + 1) // 2; pair(q, p, P20 / (f"m58/{p}.mps.gz" if q == "x1" else f"m58q/{p}_q1.mps"), th, 120)
else:
    for th in (4, 1):
        for i, p in enumerate(json.load(open(W / "analysis/verdiff_20261231/pick30.json"))): k = i + (th == 1); pair("r30", p, rb.fetch(p, W / ".miplib_cache"), th, 300)
G.unlink(); print("済み")
