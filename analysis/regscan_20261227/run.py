"""REGSCAN: 12/24 の版 (1cab956e30) と今の先端を同じ台で直列・交互に回し、個別に大きく遅くなった問題を洗い出す (HEAD5 の依頼 12-27)。
python3 run.py 一覧.json [出力.jsonl] → 既定 res.jsonl (続きから)。一覧は [[問題, スレッド数, 種, 腕, 上限秒(, 並べ替え)], ...]。
並べ替え k (1 以上) は analysis/frac_20261226/permute_mps.py の種 k で行・列を並べ替えた問題 (/home/user/perm_mps に作る)。0 か省略は元の並び。
腕は版のこと (「new@組+組」で、revert.json の組の札を足して既定を前の形に戻す。組は all・gNN・gAA-gBB、「!組」で除く): old = /home/user/es_rs_old (1cab956e30)、new = /home/user/es_rs_new (先端)。それぞれ git archive で取り出した src・python・scripts を
その場でビルドした .so で、その版の scripts/run_miplib_benchmark.py を使う。環境変数 ENOMOTO_* は渡さない (どちらも既定)。
OPENBLAS_NUM_THREADS=1・drop_caches なし。計測中の印 <git dir>/measuring を置く。LIMIT 秒 (既定 6000) を過ぎたら次を始めない。
ログは要る行だけを logs/<tag>.log.gz に、全体は /home/user/losers_full/regscan/ に残す。"""
import atexit, gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; ROOT = D.parents[1]
ARMS = {"old": Path("/home/user/es_rs_old"), "new": Path("/home/user/es_rs_new")}
VER = {a: (d / "VERSION").read_text().strip() for a, d in ARMS.items()}
sys.path.insert(0, str(ROOT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
JOBS = json.load(open(sys.argv[1])); OUT = D / (sys.argv[2] if len(sys.argv) > 2 else "res.jsonl")
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True); FULL = Path("/home/user/losers_full/regscan"); FULL.mkdir(parents=True, exist_ok=True)
LIMIT = float(os.environ.get("LIMIT", "6000")); T0 = time.time()
sh = lambda *a: subprocess.run(a, capture_output=True, text=True).stdout.strip()
MARK = Path(sh("git", "-C", str(ROOT), "rev-parse", "--absolute-git-dir")) / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat FVQq regscan {sys.argv[1]}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
atexit.register(lambda: MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n") and MARK.unlink())
KEEP = re.compile(r"^(MIP: early restart|MIP: restart|MIP: new incumbent|MIP: root heuristic|MIP: solve returned|MIP: root LP [0-9-]|MIP: cut loop done|MIP: ROOTRESTART2|MIP: presolve|MIP: +[0-9.]+s nodes|TRSTAT)")
done = {(r["problem"], r["threads"], r["seed"], r["arm"], r.get("perm", 0)) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
CPU = next(l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name"))
PERM = Path("/home/user/perm_mps"); PERM.mkdir(exist_ok=True)
def permuted(p, mps, k):
    dst = PERM / f"{p}_p{k}.mps"
    if not dst.exists():
        src = mps
        if str(mps).endswith(".gz"):
            (PERM / "tmp").mkdir(exist_ok=True); src = PERM / "tmp" / Path(str(mps)[:-3]).name  # 乱数は元のファイル名で決まるので名を保つ
            with gzip.open(mps, "rt") as a, open(src, "w") as b: b.writelines(a)
        subprocess.run([sys.executable, "-I", str(ROOT / "analysis/frac_20261226/permute_mps.py"), str(src), str(dst), str(k)], check=True)
        if src != mps: src.unlink()
    return dst
for job in JOBS:
    p, th, seed, arm, tl = job[:5]; perm = job[5] if len(job) > 5 else 0
    if (p, th, seed, arm, perm) in done: continue
    if time.time() - T0 > LIMIT: print("区切り", flush=True); break
    mps = rb.fetch(p, ROOT / ".miplib_cache")
    if perm: mps = permuted(p, mps, perm)
    W = ARMS[arm.split("@")[0]]
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    if "@" in arm:
        RV = json.load(open(D / "revert.json")); ks = sorted(x for x in RV if not x.startswith("_"))
        def pick(t):  # all・gNN (名の頭)・gAA-gBB (範囲)
            if t == "all": return [k for k in ks if k.startswith("g")]
            if "-" in t: a, b = t.split("-"); return [k for k in ks if a <= k[:3] <= b]
            return [k for k in ks if k == t or k[:3] == t]
        inc, *exc = arm.split("@")[1].split("!")  # 「!」の後は除く (例 all!g01-g08)
        use = [k for t in inc.split("+") for k in pick(t)]
        for t in exc: use = [k for k in use if k not in pick(t)]
        for k in use: env.update(RV[k])
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(W / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_THREADS=str(th))
    tag = f"{p}_t{th}_s{seed}" + (f"_p{perm}" if perm else "") + f"_{arm}_tl{tl}" + os.environ.get("TAG", ""); fo, fe = FULL / f"{tag}.out", FULL / f"{tag}.err"
    t0 = time.time()
    with open(fo, "w") as o, open(fe, "w") as e:
        try: rc = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", str(th)], env=env, stdout=o, stderr=e, cwd="/", timeout=tl + 400).returncode
        except subprocess.TimeoutExpired: rc = "timeout"
    res = next((json.loads(l) for l in reversed(fo.read_text(errors="replace").splitlines()) if l.startswith("{")), None) or {"status": "killed" if rc == "timeout" else "crash", "rc": rc}
    with gzip.open(LOGS / f"{tag}.log.gz", "wt") as f:
        f.writelines(l for l in open(fe, errors="replace") if KEEP.match(l))
    keep = {k: res.get(k) for k in ("status", "objective", "bound", "nodes", "time", "root_bound", "first_solution_time", "first_solution_objective", "trace")}
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "threads": th, "seed": seed, "arm": arm, "perm": perm, "tl": tl, "src": VER[arm.split("@")[0]][:10], "cpu": CPU, "result": keep, "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
    print(tag, res.get("status"), res.get("time") and round(res["time"], 1), flush=True)
