"""最適解を渡す走と既定の走: python3 run.py <A|B> <opt|def> <解の所> <作業木> [秒=600] [問題 ...]。結果は res.jsonl、ログは logs/。続きから回る。直列、4T、種 1、相対ギャップ 1e-4 (rel240g と同じ)。
opt: ENOMOTO_MIP_START_FILE だけを渡す (打ち切り値は渡さない: 渡すと前処理まで打ち切り値を使い、いつもの暫定解と違う)。最初の前処理で解が落ちたら (dropped) すぐ止め、
     ENOMOTO_MIP_CUTOFF (最適値 + 1e-6 * max(1, |最適値|)、目的の向きに緩く) と ENOMOTO_MIP_CUTOFF_USER_TREE=1 で走り直す (札 mode=cutoff)。
def: 札 opt で解けた (下界が最適値の 1e-4 以内に届いたものも含む)問題だけを既定で 1 回。"""
import atexit, gzip, json, os, re, signal, subprocess, sys, threading, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
g, arm, S, WT = sys.argv[1], sys.argv[2], Path(sys.argv[3]).resolve(), Path(sys.argv[4]).resolve(); TL = float(sys.argv[5]) if len(sys.argv) > 5 else 600.0; ONLY = sys.argv[6:]
OUT = D / ("res.jsonl" if TL == 600 else "res_try.jsonl"); LOGS = D / ("logs" if TL == 600 else "logs_try"); LOGS.mkdir(exist_ok=True)
G = json.load(open(D / "groups.json")); I = json.load(open(D / "solinfo.json")); SRC = (WT / "commit").read_text().strip()[:10]
rows = [json.loads(l) for l in open(OUT)] if OUT.exists() else []; done = {(r["arm"], r["problem"]) for r in rows}
hit = lambda r: (b := r["result"].get("bound")) is not None and abs(b - G["info"][r["problem"]]["opt"]) <= 1.001e-4 * max(1, abs(G["info"][r["problem"]]["opt"]))  # 下界が届いた = 解を持っていれば解けた
solved = {r["problem"] for r in rows if r["arm"] == "opt" and (r["result"].get("status") in ("optimal", "infeasible") or hit(r))} | {"ns1952667", "supportcase42", "rail01", "map10"}  # 後の 3 問は解けないが下界が大きく上がったので、HEAD5 の了解で既定も 1 回
MARK = Path(subprocess.run(["git", "-C", str(MAIN), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat oracle {g} {arm}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
@atexit.register
def _un():
    if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": str(WT / "python"), "ENOMOTO_MIP_LOG": "1", "ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_REL_GAP": "1e-4", "ENOMOTO_MIP_THREADS": "4"}
def maximize(p):
    for l in open(MAIN / ".miplib_cache" / f"{p}.mps"):
        t = l.split()
        if t and (t[0].startswith("MAX") or (t[0] == "OBJSENSE" and len(t) > 1 and t[1].startswith("MAX"))): return True
        if t and t[0] == "ROWS": return False
INC = re.compile(r"SHRINK presolve end: restart 0,.*?incumbent (\S+),")
def go(p, env, watch):
    t0 = time.time(); st = dict(rss=0, dropped=False, accepted=None); err = []
    pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(MAIN / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(TL), "--threads", "4"], env=base | env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace", cwd="/")
    def rd():
        for l in pr.stderr:
            err.append(l)
            if st["accepted"] is None and "start solution from before the restart: accepted" in l: st["accepted"] = l.strip().endswith("true"); st["acc_line"] = len(err)
            if watch and st["accepted"] is None and "start solution is not feasible in the presolved problem" in l: st["dropped"] = True; pr.kill()
            m = INC.search(l) if "start_inc" not in st else None
            if m:  # 根の始めの暫定解が渡した解か。前処理で列の数が変わると知らせなしに捨てられ、前処理の中で見つけた別の解が「accepted true」と出る
                st["start_inc"] = m[1]; o = I[p]["obj"]
                try: same = abs(abs(float(m[1])) - abs(o)) <= 1e-5 * max(1.0, abs(o))
                except ValueError: same = False
                if watch and not same: st["dropped"] = True; pr.kill()
            if watch and st["accepted"] is False: st["dropped"] = True; pr.kill()
    def rss():
        while pr.poll() is None:
            try: st["rss"] = max(st["rss"], next(int(l.split()[1]) for l in open(f"/proc/{pr.pid}/status") if l.startswith("VmHWM")))
            except (OSError, StopIteration): return
            time.sleep(0.5)
    a = threading.Thread(target=rd); a.start(); threading.Thread(target=rss, daemon=True).start()
    killer = threading.Timer(TL * 1.5 + 120, pr.kill); killer.start(); out = pr.stdout.read(); rc = pr.wait(); a.join(); killer.cancel()
    res = next((json.loads(l) for l in reversed(out.splitlines()) if l.startswith("{")), {"status": "crash", "rc": rc})
    return res, st, out + "\n" + "".join(err), round(time.time() - t0, 1)
T00 = time.time(); MINS = float(os.environ.get("ORACLE_MINS", "1e9"))  # この分を過ぎたら次の問題を始めない (push の切れ目)
for p in (ONLY or G[g]):
    if (arm, p) in done or (arm == "def" and p not in solved): continue
    if time.time() - T00 > MINS * 60: print("### 続きあり", flush=True); sys.exit(3)
    if arm == "opt" and p == "ns1952667": continue  # 目的が 0 で、解があれば自明
    if (arm, p) in done or (arm == "def" and p not in solved): continue
    mode, env = "default", {}
    if arm == "opt": mode, env = "start", {"ENOMOTO_MIP_START_FILE": str(S / f"{p}.txt")}
    nosol = arm == "opt" and not (S / f"{p}.txt").exists()  # .sol が無い問題は始めから打ち切り値
    if nosol: wall, st = 0.0, dict(dropped=True)
    else: res, st, log, wall = go(p, env, arm == "opt")
    if st["dropped"]:
        o = I[p]["obj"]; e = 1e-6 * max(1.0, abs(o)); first = wall; lost = st.get("start_inc")
        mode, env = "cutoff", {"ENOMOTO_MIP_CUTOFF": repr(o - e if maximize(p) else o + e), "ENOMOTO_MIP_CUTOFF_USER_TREE": "1"}
        res, st, log, wall = go(p, env, False); st["dropped_at"] = first; st["first_inc"] = lost
    with gzip.open(LOGS / f"{arm}_{p}.log.gz", "wt") as f: f.write(log)
    with open(OUT, "a") as f: f.write(json.dumps(dict(problem=p, group=g, arm=arm, mode=mode, tl=TL, src=SRC, st=st, result=res, wall=wall, at=time.strftime("%m-%d %H:%M:%S"))) + "\n")
    print(arm, p, mode, st.get("accepted"), res.get("status"), res.get("time"), res.get("objective"), res.get("bound"), flush=True)
print("### 済み", g, arm, flush=True)
