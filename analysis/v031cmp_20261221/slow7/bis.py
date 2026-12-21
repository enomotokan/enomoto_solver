"""30n20b8 1T の遅れの元を、v031 (c515cc5d5a) と先端 (de6edc1eb6) の間で二分探索する (HEAD5 2026-12-21)。リポジトリの根から:
    python3 analysis/v031cmp_20261221/slow7/bis.py <版> [--wt 作業木] [--env K=V ...] [--tag 名]
- 作業木 (既定 ../es_bis) を <版> に detach で合わせ、cargo build --release して .so を python/ に写す (計測の前。計測中の印があれば止まる)。
  --wt ../es_v031 のように build 済みの作業木を渡すと、版が合っていることだけ確かめて build しない。
- そのあと 30n20b8 を 1T・600 秒・種 1・2 で解き、slow7/bis.jsonl に書く。解き方・環境は run7.py と同じ (ENOMOTO_ を外して種だけ置き、--env を足す)。
- --prob で問題を変えられる (既定 30n20b8、1T のまま)。
- --patch ファイルで、es_bis に当ててから build する (slow7/lcgb_parts.patch: ENOMOTO_T_LCGB_OFF=1・2・3 で LCGBANK_FIX の b の (1)・(2)・(3) を外す)。
- 同じ (版, パッチ, tag, 種) の行があれば飛ばす。計測中の印を置く。drop_caches は使わない。"""
import json, os, socket, subprocess, sys, sysconfig, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
ROOT = D.parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
a = sys.argv[1:]
REV = a.pop(0)
WT = ROOT.parent / "es_bis"; EXTRA = {}; TAG = ""; PATCH = None; PROB = "30n20b8"
while a:
    k = a.pop(0)
    if k == "--wt": WT = Path(a.pop(0)).resolve()
    elif k == "--env": kk, vv = a.pop(0).split("=", 1); EXTRA[kk] = vv
    elif k == "--tag": TAG = a.pop(0)
    elif k == "--prob": PROB = a.pop(0)
    elif k == "--patch": PATCH = Path(a.pop(0)).resolve()
    else: sys.exit(f"知らない引数 {k}")
P, TH, TL, SEEDS = PROB, 1, 600, (1, 2)
OUT = D / "bis.jsonl"
GITDIR = Path(subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
M = GITDIR / "measuring"
if M.exists():
    pid = M.read_text().split("\n")[0].removeprefix("pid ")
    if subprocess.run(["kill", "-0", pid], capture_output=True).returncode == 0: sys.exit(f"計測中 ({M})")
C = subprocess.run(["git", "-C", str(ROOT), "rev-parse", REV + "^{commit}"], capture_output=True, text=True, check=True).stdout.strip()
if not WT.exists():
    subprocess.run(["git", "-C", str(ROOT), "worktree", "add", "-q", "--detach", str(WT), C], check=True)
if WT.name == "es_bis":
    cur = subprocess.run(["git", "-C", str(WT), "diff", "HEAD"], capture_output=True, text=True).stdout
    hd = subprocess.run(["git", "-C", str(WT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    want = PATCH.read_text() if PATCH else ""
    if not (hd == C and cur == want):  # 版とパッチが合っていなければ合わせ直す (合っていれば build はほぼ何もしない)
        assert cur == "" or (PATCH and cur == want) or cur == (D / "lcgb_parts.patch").read_text(), "es_bis に知らない変更がある"
        subprocess.run(["git", "-C", str(WT), "checkout", "-q", "--", "."], check=True)
        subprocess.run(["git", "-C", str(WT), "checkout", "-q", "--detach", C], check=True)
        if PATCH: subprocess.run(["git", "-C", str(WT), "apply", str(PATCH)], check=True)
    b = subprocess.run(["cargo", "build", "--release"], cwd=WT, capture_output=True, text=True)
    assert b.returncode == 0, b.stderr[-3000:]
    so = WT / "python/enomoto_solver" / ("_core" + sysconfig.get_config_var("EXT_SUFFIX"))
    so.write_bytes((WT / "target/release/lib_core.so").read_bytes())
h = subprocess.run(["git", "-C", str(WT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
assert h == C, (h, C)
PD = subprocess.run(["git", "-C", str(WT), "diff", "HEAD", "--", "src", "python"], capture_output=True, text=True).stdout
assert PD == (PATCH.read_text() if PATCH else ""), f"{WT} の変更がパッチと合わない"
PNAME = PATCH.name if PATCH else ""


def env_for(seed):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env["PYTHONPATH"] = str(WT / "python") + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env["OPENBLAS_NUM_THREADS"] = "1"
    env["ENOMOTO_T_MIP_SEED"] = str(seed)
    env.update(EXTRA)
    return env


p = subprocess.run([sys.executable, "-c", "import enomoto_solver as e; print(e.__file__)"], capture_output=True, text=True, env=env_for(1), cwd="/").stdout.strip()
assert p.startswith(str(WT / "python") + "/"), p
CPU = next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), "?")
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        if r["result"].get("status") not in ("crash", "killed"): done.add((r["problem"], r["commit"], r.get("patch", ""), r["tag"], r["seed"]))
M.write_text(f"pid {os.getpid()}\nwhat v031cmp slow7 bis → {OUT.name}\n")
mps = rb.fetch(P, ROOT / ".miplib_cache")
try:
    for seed in SEEDS:
        if (P, C, PNAME, TAG, seed) in done: continue
        t0 = time.time()
        with tempfile.TemporaryFile("w+") as ef:
            try:
                pr = subprocess.run([sys.executable, str(ROOT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", str(TH)],
                                    cwd="/", env=env_for(seed), stdout=subprocess.PIPE, stderr=ef, text=True, timeout=TL + 300)
                out, rc = pr.stdout, pr.returncode
            except subprocess.TimeoutExpired:
                out, rc = "", "killed"
        try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
        except Exception: res = {"status": "killed" if rc == "killed" else "crash", "returncode": rc}  # noqa: BLE001
        res.pop("trace", None)
        with open(OUT, "a") as f:
            f.write(json.dumps({"problem": P, "threads": TH, "seed": seed, "tl": TL, "tag": TAG, "env": EXTRA, "result": res, "wall": round(time.time() - t0, 1),
                                "commit": C, "patch": PNAME, "host": socket.gethostname(), "cpu": CPU, "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
        print(C[:10], TAG, seed, res.get("status"), res.get("objective"), round(res.get("time") or 0, 1), res.get("nodes"), flush=True)
finally:
    if M.exists() and M.read_text().startswith(f"pid {os.getpid()}\n"): M.unlink()
