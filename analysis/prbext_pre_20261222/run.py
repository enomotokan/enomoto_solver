"""PRBEXT の既定化 (12-21) で前処理が長くなった問題の洗い出し (HEAD5 の依頼 2026-12-22、HJZ2 の ns1760995 の件: 前処理 24 → 556 秒)。
作業木 (版 ec7f03d696 をビルドしたもの) の根で:
    PYTHONPATH=$PWD/python OPENBLAS_NUM_THREADS=1 python3 analysis/prbext_pre_20261222/run.py [出力]   (既定 res_Jhri.jsonl)
- 問題: analysis/coll2017_20261219/problems.json の all (collection 372 問) から P58 (analysis/cbcimpl_20261029/probs.py) を除いた 356 問。
- 腕: def (既定) と p0 (ENOMOTO_MIP_PRBEXT=0)。1T・120 秒・種 1。同じ問題の 2 腕は続けて解き、腕の順は問題ごとに入れ替える。
- どの腕にも ENOMOTO_MIP_LOG=1 (道筋は変えない) を付け、標準エラーから次を拾う (どれも求解の始めからの秒):
  pre = 最初の `MIP: SHRINK presolve end: restart 0, t ..s` (前処理の終わり)、
  lp_in = 最初の `MIP: solving the root LP (..s)` (根の LP に入った時刻)、
  lp_out = 最初の `MIP: root LP <値> (.. iters, ..s)` (根の LP から返った時刻)、prb = PRBEXT を含む行 (最後の 3 行)。
  返った時刻 (result.time) が上限を越えたかは集計 (summ.py) で見る。
- 上限 + 300 秒を過ぎたら打ち切って killed とする。止めても同じコマンドで続きから回る (crash・fetch_error・killed 以外の行は飛ばす)。
- 始めに、import される enomoto_solver がこの作業木の中のもので、src にコミットしていない変更がないかを確かめる。計測中の印は主の作業木の .git/measuring に置く。"""
import json, os, re, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts")); sys.path.insert(0, str(WT / "analysis/cbcimpl_20261029"))
import run_miplib_benchmark as rb  # noqa: E402
from probs import PROBS as P58  # noqa: E402

TL = 120
SEED = 1
ARMS = {"def": {}, "p0": {"ENOMOTO_MIP_PRBEXT": "0"}}
ALL = json.loads((WT / "analysis/coll2017_20261219/problems.json").read_text())["all"]
PROBS = [p for p in ALL if p not in set(P58)]
# 分担 (HEAD5 の 12-22 の指示で後ろ半分を Ei45 に渡した): PRB_FROM・PRB_TO で PROBS[from:to] だけを回す (腕の順は元の添字で決める)
LO, HI = int(os.environ.get("PRB_FROM", "0")), int(os.environ.get("PRB_TO", str(len(PROBS))))
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "res_Jhri.jsonl"
CACHE = Path(os.environ.get("PRB_CACHE", str(WT / ".miplib_cache")))

_cur = subprocess.run([sys.executable, "-c", "import enomoto_solver as e; print(e.__file__)"], capture_output=True, text=True, cwd="/").stdout.strip()
if not _cur.startswith(str(WT)):
    sys.exit(f"入っている enomoto_solver ({_cur}) がこの作業木のものでない")
if subprocess.run(["git", "-C", str(WT), "diff", "--quiet", "HEAD", "--", "src", "Cargo.toml", "Cargo.lock"]).returncode != 0:
    sys.exit("src にコミットしていない変更がある")
SRC = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
print("版:", SRC, _cur, "問題", len(PROBS), "範囲", LO, HI, flush=True)

done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l)
            if r["result"].get("status") not in ("crash", "fetch_error", "killed"): done.add((r["problem"], r["arm"]))

RE_PRE = re.compile(r"^MIP: SHRINK presolve end: restart 0, t ([0-9.]+)s")
RE_IN = re.compile(r"^MIP: solving the root LP \(([0-9.]+)s\)")
RE_OUT = re.compile(r"^MIP: root LP [-+0-9.eE]+ \(\d+ iters, ([0-9.]+)s\)")


def first(rx, lines):
    for l in lines:
        m = rx.match(l)
        if m: return float(m.group(1))
    return None


def run(arm, mps):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ARMS[arm]); env["OPENBLAS_NUM_THREADS"] = "1"
    env.update({"ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": str(SEED), "ENOMOTO_MIP_LOG": "1"})
    t0 = time.time(); killed = False
    with tempfile.TemporaryFile("w+") as ef:
        pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "1"],
                              cwd="/", env=env, stdout=subprocess.PIPE, stderr=ef, text=True)
        while pr.poll() is None:
            time.sleep(0.5)
            if time.time() - t0 > TL + 300: pr.kill(); killed = True; break
        out, _ = pr.communicate()
        ef.seek(0); lines = ef.read().splitlines()
    try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "killed" if killed else "crash", "returncode": pr.returncode}  # noqa: BLE001
    res["pre"] = first(RE_PRE, lines); res["lp_in"] = first(RE_IN, lines); res["lp_out"] = first(RE_OUT, lines)
    res["prb"] = [l.strip()[:400] for l in lines if "PRBEXT" in l][-3:]
    return res, round(time.time() - t0, 1)


M = Path(subprocess.run(["git", "-C", "/home/user/enomoto_solver", "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
M.write_text(f"pid {os.getpid()}\nwhat prbext_pre → {OUT}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
try:
    for i, p in enumerate(PROBS):
        if not LO <= i < HI: continue
        arms = ["def", "p0"] if i % 2 == 0 else ["p0", "def"]
        if all((p, a) in done for a in arms): continue
        try: mps = rb.fetch(p, CACHE)
        except Exception as e:  # noqa: BLE001
            with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "arm": "def", "result": {"status": "fetch_error", "error": str(e)[:200]}}) + "\n")
            continue
        for arm in arms:
            if (p, arm) in done: continue
            res, wall = run(arm, mps)
            with open(OUT, "a") as f:
                f.write(json.dumps({"problem": p, "arm": arm, "seed": SEED, "tl": TL, "threads": 1, "src": SRC, "result": res, "wall": wall, "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
            print(p, arm, res.get("status"), round(res.get("time") or 0, 1), res["pre"], res["lp_in"], res["lp_out"], flush=True)
finally:
    if M.exists() and M.read_text().startswith(f"pid {os.getpid()}\n"): M.unlink()
