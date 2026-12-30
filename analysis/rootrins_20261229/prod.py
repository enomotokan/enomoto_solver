"""元の問題を通しで解く (4T・直列): python3 prod.py 仕事.json 出力.jsonl。仕事 = [[名前, MPS, 腕, 種, 秒の上限, (あれば) 打ち切る秒], ...]
腕 = + でつなぐ: def、n<文字> (ENOMOTO_MIP_NESTHS)、la (ENOMOTO_MIP_LMBOOST_ASYNC=1)、l0 (ENOMOTO_MIP_LMBOOST=0)、bf (ENOMOTO_MIP_BALCUT=f)、H (HiGHS 1.16.1)。
結果に、値・下界・秒・最初の解の秒・暫定解の列 (秒, 値, 出どころ)・根の被約費用のサブ MIP の始まりの秒と結果・木の始まりの秒を書く。計測中の印を置く。"""
import atexit, json, os, re, subprocess, sys
import clock
import time
from pathlib import Path
RR = Path(os.environ["RR"]); R = Path(__file__).resolve().parents[2]; V = Path(os.environ.get("VER", R)); out = Path(sys.argv[2]); (RR / "plog").mkdir(exist_ok=True)
M = R / ".git/measuring"; M.write_text(f"pid {os.getpid()}\nwhat rootrins prod\n"); atexit.register(lambda: M.unlink(missing_ok=True))
T0 = time.time()
done = {(r["name"], r["arm"], r["seed"]) for r in map(json.loads, open(out))} if out.exists() else set()
for name, mps, arm, seed, tl, *kl in json.load(open(sys.argv[1])):
    if (name, arm, seed) in done: continue
    if time.time() - T0 + tl + 60 > 7100: print('続きあり', name, arm, seed, flush=True); break  # 1 回の呼び出しは 2 時間まで
    env = {k: v for k, v in os.environ.items() if k != "RR" and not k.startswith("ENOMOTO_")}; env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(V / "python"))
    if arm != "H":
        env.update(ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=str(seed))
        for a in arm.split("+"):
            if a[0] == "n": env["ENOMOTO_MIP_NESTHS"] = a[1:]
            if a == "bf": env["ENOMOTO_MIP_BALCUT"] = "f"
            if a == "la": env["ENOMOTO_MIP_LMBOOST_ASYNC"] = "1"
            if a == "l0": env["ENOMOTO_MIP_LMBOOST"] = "0"
    P = subprocess.Popen([sys.executable, str(V / "analysis/rel240g_20261228/worker.py"), "highs" if arm == "H" else "ours", mps, str(tl), "4", "1e-4"], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd="/")
    # 時間の上限は根のヒューリスティクスの枠 (ROOTCAP) を変えるので、本番の値のまま渡し、打ち切りは外から止める
    try: so, se = P.communicate(timeout=kl[0] if kl else None)
    except subprocess.TimeoutExpired: P.kill(); so, se = P.communicate()
    (RR / "plog" / f"{name}_{arm}_{seed}.log").write_text(so + "\n" + se)
    L = [x for x in so.splitlines() if x.startswith("{")]; q = json.loads(L[-1]) if L else dict(status="打ち切り" if kl and P.returncode == -9 else "crash"); e = se
    inc = clock.inc(e)[0]  # 再スタートで 0 に戻る時計を直す
    rr = re.findall(r"parallel sub-MIP \(root reduced cost\): status (\S+), nodes (\d+), objective (.*?), (\S+)s", e)
    lb = re.search(r"LMBOOST: (?:background threads )?stopped.* after (\S+)s", e); rs = re.search(r"after root heuristics: incumbent.*\((\S+)s\)", e)
    r = dict(name=name, arm=arm, seed=seed, tl=tl, **{k: q.get(k) for k in ("status", "objective", "bound", "nodes", "time", "first")}, inc=inc, rrc=rr[:2], lmboost=float(lb[1]) if lb else None, rootheur_end=float(rs[1]) if rs else None)
    with open(out, "a") as f: f.write(json.dumps(r) + "\n")
    print(name, arm, seed, q.get("status"), q.get("objective"), q.get("bound"), inc[-1:] , rr[:2], r["lmboost"], r["rootheur_end"], flush=True)
