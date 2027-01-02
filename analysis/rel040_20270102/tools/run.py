"""版の比べ (A = 0.3.11、B = 開発の先端): run.py p58|lp|r60|redo [...]。同じ台で、同じ入力の 2 つの版を続けて回し、先に回す方を交互に替える。1 本ずつ。
続きから回れる (runs.jsonl にある走は飛ばす)。STOP のファイルがあれば組の切れ目で止まる。redo は redo.txt の行「問題 スレッド 並べ替えの種 秒」を、両方の版とも ENOMOTO_MIP_REORDER=0 で回す。"""
import json, os, subprocess, sys, time
from pathlib import Path
V = Path("/home/user/rel040"); H = Path(__file__).resolve().parents[1]; W = H.parents[1]; O = V / "runs.jsonl"; C = W / ".miplib_cache"; G = W / ".git/measuring"
if G.exists() and Path("/proc/" + G.read_text().split()[1]).exists(): sys.exit("ほかの計測中")
done = {tuple(json.loads(l)[k] for k in ("set", "problem", "th", "ver")) for l in open(O)} if O.exists() else set()
base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_") and k != "PYTHONPATH"}; base.update(OPENBLAS_NUM_THREADS="1")
def one(s, p, mps, th, tl, ver, kind, ex):
    if (s, p, th, ver) in done: return
    e = open(V / "err.txt", "w+"); t = time.time()
    pr = subprocess.Popen([sys.executable, str(H / "tools/w.py"), str(V / ver), str(mps), str(tl), str(th), kind], cwd="/", env=dict(base, **ex), stdout=subprocess.PIPE, stderr=e, text=True)
    try: out = pr.communicate(timeout=tl + 300)[0]; r = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except subprocess.TimeoutExpired: pr.kill(); pr.communicate(); r = dict(status="killed", time=time.time() - t)
    except (IndexError, ValueError): e.seek(0); r = dict(status="crash", rc=pr.returncode, err=e.read()[-300:], time=time.time() - t)
    r = dict(set=s, problem=p, th=th, ver=ver, tl=tl, **r, wall=round(time.time() - t, 1), at=time.strftime("%m-%d %H:%M:%S"), **({"env": ex} if ex else {})); open(O, "a").write(json.dumps(r, ensure_ascii=False) + "\n")
k = 0; VS = os.environ.get("REL040_VERS", "A B2").split()  # 比べる 2 つの版 (P58 と LP は A B、2027-01-02 06:20 UTC の後は A B2)
def pair(s, p, mps, th, tl, kind="mip", ex={}):
    global k
    if (V / "STOP").exists(): print("止めた", time.strftime("%m-%d %H:%M"), flush=True); G.unlink(missing_ok=True); sys.exit(3)
    for v in (VS if k % 2 == 0 else VS[::-1]): one(s, p, mps, th, tl, v, kind, ex)
    k += 1
G.write_text(f"pid {os.getpid()}\nwhat rel040_20270102\n")
for mode in sys.argv[1:]:
    k = 0
    if mode == "p58":
        for i, p in enumerate((H / "p58.txt").read_text().split()):
            for j, (th, q) in enumerate([(4, "x1"), (1, "x1"), (4, "q1"), (1, "q1")]): k = i + (j + 1) // 2; pair(q, p, C / f"{p}.mps" if q == "x1" else V / f"q1/{p}.mps", th, 300)
    elif mode == "p58b":  # 直しで道筋が変わった問題と上限に当たった問題だけ。p58b.txt の行「問題 x1|q1 スレッド」、組の名は x1b・q1b
        for k0, l in enumerate(open(H / "p58b.txt")): p, q, th = l.split(); k = k0; pair(q + "b", p, C / f"{p}.mps" if q == "x1" else V / f"q1/{p}.mps", int(th), 300)
    elif mode == "lp":
        for i, l in enumerate(open(H / "lp60.txt")):
            for th in (1, 4): k = i + (th == 4); pair("lp", l.split()[0], V / f"lp/{l.split()[0]}.mps", th, 120, "lp")
    elif mode == "r60":
        for i, p in enumerate((H / os.environ.get("REL040_R60", "r60.txt")).read_text().split()):
            for th in (4, 1): k = i + (th == 1); pair("r60", p, C / f"{p}.mps", th, 300)
    elif mode == "redo":
        for l in open(H / "redo.txt"): p, th, q, tl = l.split(); pair("redo_q" + q, p, V / f"q{q}/{p}.mps", int(th), int(tl), "mip", {"ENOMOTO_MIP_REORDER": "0"})
    print("済み", mode, time.strftime("%m-%d %H:%M"), flush=True)
G.unlink(missing_ok=True)
