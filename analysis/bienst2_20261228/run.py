"""bienst2 の根のカットを並び・種ごとに比べる: python3 run.py 一覧.json。一覧は [[問題, スレッド, 種, 並び(0=元、"3r"・"3c" は種 3 で行だけ・列だけ), 上限秒, 腕の名, {環境変数}], ...]。
直列で一覧の順に回し、res.jsonl に足す (続きから)。ログの全体は /home/user/losers_full/bienst2/ に残す。版は /home/user/es_cut (VERSION)。
計測中の印 <git dir>/measuring を置く。LIMIT 秒 (既定 6000) を過ぎたら次を始めない。"""
import atexit, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; ROOT = D.parents[1]; W = Path(os.environ.get("CUT_SRC", "/home/user/es_cut")); FULL = Path("/home/user/losers_full/bienst2"); FULL.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
sh = lambda *a: subprocess.run(a, capture_output=True, text=True).stdout.strip()  # noqa: E731
G = Path(sh("git", "-C", str(ROOT), "rev-parse", "--absolute-git-dir")) / "measuring"
if G.exists(): sys.exit("ほかの計測中")
G.write_text(f"pid {os.getpid()}\nwhat SWEEP-CUTS bienst2\nstart {time.strftime('%F %T')}\n"); atexit.register(lambda: G.unlink(missing_ok=True))
VER = sh("git", "-C", str(W), "rev-parse", "--short=10", "HEAD") + ("+" if sh("git", "-C", str(W), "status", "--short", "--", "src") else "")
OUT = D / "res.jsonl"; done = {(r["p"], r["th"], r["seed"], r["k"], r["tl"], r["arm"], r["ver"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
PERM = Path("/home/user/perm_mps"); PERM.mkdir(exist_ok=True); T0 = time.time()
for p, th, seed, k, tl, arm, env1 in json.load(open(sys.argv[1])):
    if (p, th, seed, k, tl, arm, VER) in done: continue
    if time.time() - T0 > float(os.environ.get("LIMIT", "6000")): print("区切り"); break
    s = Path(rb.fetch(p, ROOT / ".miplib_cache"))
    if k:
        q = PERM / f"{p}__q{k}.mps"
        if not q.exists(): subprocess.run([sys.executable, "-I", str(ROOT / "analysis/frac_20261226/permute_mps.py"), str(s), str(q), str(k).rstrip("rc"), *([str(k)[-1]] if str(k)[-1] in "rc" else [])], check=True)
        s = q
    e = {a: b for a, b in os.environ.items() if not a.startswith("ENOMOTO_")}
    e.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(W / "python"), ENOMOTO_MIP_THREADS=str(th), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=str(seed)); e.update(env1)
    r = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(s), "--time-limit", str(tl), "--threads", str(th)], env=e, cwd="/", capture_output=True, text=True)
    (FULL / f"{p}_t{th}_s{seed}_q{k}_tl{tl}_{arm}.log").write_text(r.stderr + r.stdout)
    js = [l for l in r.stdout.splitlines() if l.startswith("{")]; x = json.loads(js[-1]) if js else {"status": "crash"}
    with open(OUT, "a") as f: f.write(json.dumps(dict(p=p, th=th, seed=seed, k=k, tl=tl, arm=arm, env=env1, ver=VER, **{c: x.get(c) for c in ("status", "time", "nodes", "root_lp_value", "root_bound", "bound", "objective")}, at=time.strftime("%m-%d %H:%M:%S"))) + "\n")
    print(p, f"{th}T s{seed} q{k}", arm, x.get("status"), round(x.get("time") or -1, 1), x.get("root_bound"), x.get("bound"), x.get("nodes"), flush=True)
print("end")
