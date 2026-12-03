"""段 1 (core の役 `ENOMOTO_MIP_CORE`) の前後比べ: python cmp.py [出力 (既定 res_cmp.jsonl)] → 1 行 1 回。途中から再開できる。
問題は 2.5 節の「core が効いた 10 問」と、LP の強い問題 (集合分割・被覆系 5 問と n3div36。2.5 節で nocore が勝った側)。
設定は base = `HYBRID=t` + `LBBOARD=1`、core = それに `CORE=1` を足したもの、core_r = `CORE=r` を足したもの。1・4 スレッド、種 1、60 秒。
呼び方は analysis/cpsat_20261202/worker.py の ours と同じ形で、ログを残すために台本の中で直接呼ぶ (1 回目の res_cmp_v1.jsonl は worker.py 経由でログが無い)。1 問の回は続けて回す。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "res_cmp.jsonl"
GOOD = ["co-100", "comp07-2idx", "comp21-2idx", "cvs16r128-89", "mzzv11", "neos-3381206-awhea", "proteindesign121hz512p9",
        "rococoC10-001000", "splice1k1", "supportcase10"]
STRONG = ["air03", "air05", "nw04", "sp97ar", "fast0507", "n3div36"]
B = "ENOMOTO_MIP_HYBRID=t ENOMOTO_MIP_LBBOARD=1"
CONFS = {"base": B, "core": B + " ENOMOTO_MIP_CORE=1", "core_r": B + " ENOMOTO_MIP_CORE=r"}
# 4 回目 (段 4、`CORE=r` = 目的を根の LP の双対で付け直す) は core_r だけを足して回した (base・core は 3 回目の値。`r` は CORE=r のときだけ通る道筋)
TL = 60
done = set()
if OUT.exists():
    done = {(r["problem"], r["conf"], r["threads"]) for r in map(json.loads, OUT.read_text().splitlines())}
for p in GOOD + STRONG:
    for th in (1, 4):
        for c, env in CONFS.items():
            if (p, c, th) in done:
                continue
            t0 = time.time()
            # worker.py の ours と同じ呼び方 (ENOMOTO_ の環境変数を外し、スレッド・種を置く) に、ログ (ENOMOTO_MIP_LOG) を足して標準エラーを残す
            e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            e.update(ENOMOTO_MIP_THREADS=str(th), ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1")
            for kv in env.split():
                k, v = kv.split("=", 1); e[k] = v
            r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(TL), "--threads", str(th)],
                               cwd=WT, capture_output=True, text=True, env=e, timeout=TL + 600)
            try:
                res = json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1])
            except Exception:  # noqa: BLE001
                res = {"status": "crash", "returncode": r.returncode, "tail": r.stderr[-300:]}
            # core の役と口の要約 (ログの最後の行) を残す
            core = [l for l in r.stderr.splitlines() if l.startswith("MIP: CORE:")]
            board = [l for l in r.stderr.splitlines() if l.startswith("MIP: LBBOARD: ") and "raises" in l]
            with open(OUT, "a") as f:
                f.write(json.dumps({"problem": p, "conf": c, "env": env, "threads": th, "tl": TL, "result": res, "wall": round(time.time() - t0, 1),
                                    "core_pulls": len(core), "core_last": core[-1][:400] if core else None, "board": board[-1][:400] if board else None,
                                    "nproc": os.cpu_count(), "at": time.strftime("%H:%M:%S")}) + "\n")
            print(p, th, c, res.get("status"), res.get("objective"), res.get("bound"), res.get("nodes"), round(res.get("time") or 0, 1), len(core), flush=True)
print("all-done")
