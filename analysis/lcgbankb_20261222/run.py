"""LCGBANK_FIX の b の中身の腕を 1T で並べる (analysis/lcgbankb_20261222/README.md)。
使い方 (リポジトリの根から): python3 analysis/lcgbankb_20261222/run.py 出力.jsonl 問題 腕[,腕...] 種[,種...]
- 腕: b (今の既定 = LCGBANK_FIX=abc・LCGBANK_FIXB=wrd)、ac (b なし)、それ以外は LCGBANK_FIXB の値 (rd・r・d・w など)。
- 版は環境変数 WT (既定 /home/user/es_lcgbb) の作業木の python/ を PYTHONPATH にして読む。問題は WT・主の作業木・es_rel240e の .miplib_cache から探す。
- 種ごとに腕を回す順をずらす。済んだ (問題, 腕, 種) は飛ばすので、止めても同じコマンドで続きから回る。
- 診断 ENOMOTO_MIP_DIAG_LCGB の行 (LCG の 1 回ごと) から、回数・当たり・使った秒の合計・最大の 1 回を行に入れる。ログは logs/ (gzip、コミットしない)。"""
import gzip, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = Path(os.environ.get("WT", "/home/user/es_lcgbb"))
TL = float(os.environ.get("TL", "600"))
OUT = Path(sys.argv[1]); P = sys.argv[2]; ARMS = sys.argv[3].split(","); SEEDS = [int(s) for s in sys.argv[4].split(",")]
(D / "logs").mkdir(exist_ok=True)
mps = next((c / f"{P}.mps" for c in [WT / ".miplib_cache", D.parents[1] / ".miplib_cache", Path("/home/user/es_rel240e/.miplib_cache")] if (c / f"{P}.mps").exists()), None)
if mps is None:  # なければ取ってくる
    sys.path.insert(0, str(D.parents[1] / "scripts"))
    import run_miplib_benchmark as rb  # noqa: E402
    mps = rb.fetch(P, D.parents[1] / ".miplib_cache")
commit = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        if r["result"].get("status") != "crash":
            done.add((r["problem"], r["arm"], r["seed"]))


def arm_env(a):
    if a == "b":
        return {}
    if a == "ac":
        return {"ENOMOTO_MIP_LCGBANK_FIX": "ac"}
    return {"ENOMOTO_MIP_LCGBANK_FIXB": a}


for s in SEEDS:
    k = s % len(ARMS)
    for a in ARMS[k:] + ARMS[:k]:
        if (P, a, s) in done:
            continue
        env = {kk: v for kk, v in os.environ.items() if not kk.startswith("ENOMOTO_")}
        env.update(PYTHONPATH=str(WT / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED=str(s),
                   ENOMOTO_MIP_TRACE_INC="1", ENOMOTO_MIP_DIAG_LCGB="1", **arm_env(a))
        t0 = time.time()
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(int(TL)), "--threads", "1"],
                            cwd="/", env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        js = [l for l in pr.stdout.splitlines() if l.startswith("{")]
        res = json.loads(js[-1]) if js else {"status": "crash", "returncode": pr.returncode}
        res.pop("x", None); res.pop("trace", None)
        lc = [json.loads(l[5:]) for l in pr.stderr.splitlines() if l.startswith("LCGB {")]
        used = [x["used"] for x in lc]
        lcgb = {"n": len(lc), "hits": sum(x["hit"] for x in lc), "used": round(sum(used), 2), "max_used": round(max(used, default=0.0), 2),
                "first": [[x["t"], round(x["secs"], 2), round(x["used"], 2), x["hit"]] for x in lc[:12]]}
        with gzip.open(D / "logs" / f"{P}_{a}_s{s}.err.gz", "wt") as f:
            f.write(pr.stderr)
        rec = {"problem": P, "arm": a, "seed": s, "threads": 1, "tl": TL, "result": res, "lcgb": lcgb, "commit": commit,
               "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}
        with open(OUT, "a") as f:
            f.write(json.dumps(rec) + "\n")
        print(P, a, s, res.get("status"), res.get("objective"), round(res.get("time") or 0, 1), res.get("nodes"), "LCG", lcgb["n"], lcgb["hits"], lcgb["used"], lcgb["max_used"], flush=True)
print("ALLDONE")
