"""時間の上限の超過の洗い出し (HEAD5 の依頼 2026-12-22 の 3): 手元の記録で上限を max(2 秒, 2%) より越えた当方の回を、今の版で同じ条件
(問題・スレッド数・種・上限) で回し直し、越えるかと、越えたときの段の印 (`MIP: WARNING: OVERRUN ... marks [...]`) を残す。
作業木 (直しを入れた版をビルドしたもの) の根で:
    PYTHONPATH=$PWD/python OPENBLAS_NUM_THREADS=1 python3 analysis/tlover_20261222/run_over.py [出力]   (既定 res_over.jsonl)
- 回し直す回は CASES (記録のファイル・版は README に書く)。腕は既定だけ (記録の試作の腕 fl_t4 も既定で回す)。
- ENOMOTO_MIP_LOG=1 (道筋は変えない) を付け、標準エラーの最後の 60 行と、時刻つきの段の行を残す。上限 + 300 秒で打ち切る。
- 止めても同じコマンドで続きから回る (crash・fetch_error・killed 以外の行は飛ばす)。計測中の印は主の作業木の .git/measuring に置く。"""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402

# (問題, スレッド数, 上限秒)。種はどれも 1。記録の超過 (返った秒) は README の表
CASES = [
    ("nw04", 4, 60), ("neos-3555904-turama", 4, 60), ("neos-848589", 4, 60),
    ("satellites4-25", 4, 600), ("neos-872648", 1, 600), ("neos-4972461-bolong", 4, 600), ("neos-4976951-bunnoo", 4, 600),
    ("neos-4972437-bojana", 4, 600), ("neos-5049753-cuanza", 1, 600), ("neos-5049753-cuanza", 4, 600),
    ("buildingenergy", 1, 600), ("buildingenergy", 4, 600), ("snp-02-004-104", 4, 600), ("thor50dday", 1, 600),
    ("s100", 4, 600), ("dano3_5", 1, 600),
]
SEED = 1
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "res_over.jsonl"
CACHE = Path(os.environ.get("PRB_CACHE", "/home/user/es_rk/.miplib_cache"))

_cur = subprocess.run([sys.executable, "-c", "import enomoto_solver as e; print(e.__file__)"], capture_output=True, text=True, cwd="/").stdout.strip()
if not _cur.startswith(str(WT)):
    sys.exit(f"入っている enomoto_solver ({_cur}) がこの作業木のものでない")
SRC = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
DIRTY = subprocess.run(["git", "-C", str(WT), "diff", "--quiet", "HEAD", "--", "src"]).returncode != 0
print("版:", SRC, "+src の変更" if DIRTY else "", _cur, flush=True)

done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l)
            if r["result"].get("status") not in ("crash", "fetch_error", "killed"): done.add((r["problem"], r["threads"], r["tl"]))


def run(mps, th, tl):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"OPENBLAS_NUM_THREADS": "1", "ENOMOTO_MIP_THREADS": str(th), "ENOMOTO_T_MIP_SEED": str(SEED), "ENOMOTO_MIP_LOG": "1"})
    t0 = time.time(); killed = False
    with tempfile.TemporaryFile("w+") as ef:
        pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", str(th)],
                              cwd="/", env=env, stdout=subprocess.PIPE, stderr=ef, text=True)
        while pr.poll() is None:
            time.sleep(0.5)
            if time.time() - t0 > tl + 300: pr.kill(); killed = True; break
        out, _ = pr.communicate()
        ef.seek(0); lines = ef.read().splitlines()
    try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "killed" if killed else "crash", "returncode": pr.returncode}  # noqa: BLE001
    res["over"] = [l[:2000] for l in lines if "OVERRUN" in l and "WARNING" in l]
    res["tail"] = [l[:300] for l in lines[-60:]]
    return res, round(time.time() - t0, 1)


M = Path(subprocess.run(["git", "-C", "/home/user/enomoto_solver", "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
M.write_text(f"pid {os.getpid()}\nwhat tlover → {OUT}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
try:
    for p, th, tl in CASES:
        if (p, th, tl) in done: continue
        try: mps = rb.fetch(p, CACHE)
        except Exception as e:  # noqa: BLE001
            with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "threads": th, "tl": tl, "result": {"status": "fetch_error", "error": str(e)[:200]}}) + "\n")
            continue
        res, wall = run(mps, th, tl)
        with open(OUT, "a") as f:
            f.write(json.dumps({"problem": p, "threads": th, "seed": SEED, "tl": tl, "src": SRC + ("+" if DIRTY else ""), "result": res, "wall": wall, "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
        print(p, th, tl, res.get("status"), round(res.get("time") or 0, 1), (res["over"][0][:300] if res["over"] else ""), flush=True)
finally:
    if M.exists() and M.read_text().startswith(f"pid {os.getpid()}\n"): M.unlink()
