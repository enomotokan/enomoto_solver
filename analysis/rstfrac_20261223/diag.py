"""RSTFRAC の診断 (HEAD5 の依頼 2026-12-23、利用者の承認): 木の中の再スタートのガード `K` (新たな固定 ≥ ENOMOTO_T_MIP_TREEEFF_FIX_FRAC (0.05)
× 自由な整数列、かつ効いているカットが少ない) が止めた回・通した回と、通した再スタートの縮み・その後の木の速さ・手間を集めるための走り。
リポジトリの根から:
    OPENBLAS_NUM_THREADS=1 [DIAG_THREADS=1] [DIAG_TL=300] [ES_RST=/home/user/es_rst] python3 analysis/rstfrac_20261223/diag.py
- 既定 (ENOMOTO_ を外す)・種 1・ENOMOTO_MIP_LOG=1 (表示だけ) で P58 を回し、標準エラーを logs/<問題>_t<スレッド>_s1.log.gz に残す。
  結果の行は res_diag_t<スレッド>.jsonl (止めても同じコマンドで続きから回る)。読み解きは parse.py。
- 作業木 ES_RST (既定 /home/user/es_rst、先端をビルドしたもの) の python/ を PYTHONPATH の先頭に足して読む。計測中の印を置く。"""
import atexit, gzip, json, os, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent; ROOT = D.parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
WT = Path(os.environ.get("ES_RST", "/home/user/es_rst"))
TH = int(os.environ.get("DIAG_THREADS", "1")); TL = int(os.environ.get("DIAG_TL", "300"))
PROBS = json.load(open(ROOT / "analysis/actc2_20261210/shards.json"))["P58"]
OUT = D / f"res_diag_t{TH}.jsonl"; LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
VER = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
if subprocess.run(["git", "-C", str(WT), "diff", "--quiet", "HEAD", "--", "src", "python", "Cargo.toml"]).returncode != 0:
    sys.exit(f"{WT} に変更がある")
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env["PYTHONPATH"] = str(WT / "python") + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
env.update({"OPENBLAS_NUM_THREADS": "1", "ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_LOG": "1"})
if TH > 1:
    env["ENOMOTO_MIP_THREADS"] = str(TH)
p = subprocess.run([sys.executable, "-c", "import enomoto_solver as e; print(e.__file__)"], capture_output=True, text=True, env=env, cwd="/").stdout.strip()
if not p.startswith(str(WT / "python") + "/"):
    sys.exit(f"{WT}/python を読んでいない ({p})")
GD = Path(subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
(GD / "measuring").write_text(f"pid {os.getpid()}\nwhat rstfrac diag t{TH}\n")
atexit.register(lambda: (GD / "measuring").unlink(missing_ok=True))
done = set()
if OUT.exists():
    for r in map(json.loads, open(OUT)):
        if r["result"].get("status") not in ("crash", "killed"):
            done.add(r["problem"])
for prob in PROBS:
    if prob in done:
        continue
    mps = rb.fetch(prob, ROOT / ".miplib_cache")
    t0 = time.time()
    with tempfile.TemporaryFile("w+") as ef:
        try:
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", str(TH)],
                                cwd="/", env=env, stdout=subprocess.PIPE, stderr=ef, text=True, timeout=TL + 300)
            out, rc = pr.stdout, pr.returncode
        except subprocess.TimeoutExpired:
            out, rc = "", "killed"
        ef.seek(0); err = ef.read()
    try:
        res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception:  # noqa: BLE001
        res = {"status": "killed" if rc == "killed" else "crash", "returncode": rc}
    res.pop("trace", None); res.pop("x", None)
    with gzip.open(LOGS / f"{prob}_t{TH}_s1.log.gz", "wt") as f:
        f.write(err)
    trs = [l for l in err.splitlines() if l.startswith("TRSTAT: due")]
    row = {"problem": prob, "threads": TH, "seed": 1, "tl": TL, "commit": VER, "result": res, "n_due": len(trs),
           "n_K": sum(l.rstrip().endswith("stop K") for l in trs), "n_pass": sum(l.rstrip().endswith("guard pass") for l in trs),
           "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}
    with open(OUT, "a") as f:
        f.write(json.dumps(row) + "\n")
    print(prob, res.get("status"), round(res.get("time") or 0, 1), "due", row["n_due"], "K", row["n_K"], "pass", row["n_pass"], flush=True)
print("all-done")
