"""試作 ENOMOTO_MIP_SUBOUTER (hsfast.md の 12 節) を、根のサブ MIP の弱さが出た 6 問で既定と比べる (1T・600 秒・種 1、同じ台で並べる)。
使い方 (リポジトリの根から): python3 analysis/slow_coll_20261219/subouter/six.py [秒 (既定 600)] [スレッド数 (既定 1)] [種 (既定 1)] [組 (six・slow・all、既定 six)] [出力の接尾辞]
- 組 `slow` は P58 で SUBOUTER が遅かった・速かった 7 問 (12.6 節、HEAD5 の指定)、`all` は 6 問と 7 問の 13 問。
結果は six_t<スレッド>_s<種><接尾辞>.jsonl (組が six 以外なら six の代わりに組の名前。同じ (問題, 腕) は飛ばすので、止めても同じコマンドで続きから回る)。
ログは logs/ (gzip、コミットしない)。"""
import gzip, json, os, platform, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
(D / "logs").mkdir(exist_ok=True)
TL = float(sys.argv[1]) if len(sys.argv) > 1 else 600.0
TH = int(sys.argv[2]) if len(sys.argv) > 2 else 1
SEED = int(sys.argv[3]) if len(sys.argv) > 3 else 1
SIX = ["neos-555424", "neos-3118745-obra", "neos-4805882-barwon", "uccase8", "supportcase34", "neos-555343"]
SLOW = ["10teams", "misc07", "noswot", "timtab1", "neos-911970", "supportcase26", "mas74"]
SET = sys.argv[4] if len(sys.argv) > 4 else "six"
SUF = sys.argv[5] if len(sys.argv) > 5 else ""
PROBS = {"six": SIX, "slow": SLOW, "all": SIX + SLOW}[SET]
ARMS = {"def": {}, "so": {"ENOMOTO_MIP_SUBOUTER": "1"}}
OUT = D / f"{SET}_t{TH}_s{SEED}{SUF}.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        done.add((r["problem"], r["arm"]))
commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
for i, p in enumerate(PROBS):
    order = list(ARMS) if i % 2 == 0 else list(ARMS)[::-1]
    for a in order:
        if (p, a) in done:
            continue
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(ENOMOTO_MIP_THREADS=str(TH), ENOMOTO_T_MIP_SEED=str(SEED), OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_TRACE_INC="1", **ARMS[a])
        log = D / "logs" / f"{p}_{a}_t{TH}_s{SEED}.log"
        t0 = time.time()
        with open(log, "w") as f:
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"),
                                 "--time-limit", str(int(TL)), "--threads", str(TH)], cwd=WT, env=env, stdout=subprocess.PIPE, stderr=f, text=True)
        js = [l for l in pr.stdout.splitlines() if l.startswith("{")]
        res = json.loads(js[-1]) if js else {"status": "crash", "returncode": pr.returncode}
        res.pop("x", None); res.pop("trace", None)
        inc = [l.split()[1:3] for l in open(log) if l.startswith("MIP-INC")]
        row = {"problem": p, "arm": a, "seed": SEED, "threads": TH, "tl": TL, "result": res, "inc": [(float(t), float(z)) for t, z in inc][-30:],
               "wall": round(time.time() - t0, 1), "commit": commit, "host": platform.node()}
        with open(OUT, "a") as f:
            f.write(json.dumps(row) + "\n")
        with open(log, "rb") as fi, gzip.open(str(log) + ".gz", "wb") as fo:
            fo.write(fi.read())
        log.unlink()
        print(p, a, res.get("status"), res.get("objective"), res.get("time"), flush=True)
print("ALLDONE", flush=True)
