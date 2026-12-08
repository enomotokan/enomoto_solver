"""時間の上限の超過を測る: python over.py 名前 [問題 ...] → res_<名前>.jsonl に足す (途中から再開できる)。
問題 × 1・4 スレッド × 上限 60 秒 × 種 1。ログ (ENOMOTO_MIP_LOG=1) は logs/<名前>/ に gz で置く (コミットしない)。
環境変数は、この台本を呼ぶときの ENOMOTO_* をそのまま渡す (試作の確かめ用)。外から上限 + 300 秒で止める (止めたら status killed)。"""
import gzip, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
PROBS = ["nw04", "cryptanalysiskb128n5obj14", "app1-1", "neos859080", "savsched1", "snp-02-004-104", "neos-3555904-turama",
         "square47", "buildingenergy", "s250r10", "neos-631710", "supportcase19", "roi5alpha10n8", "dano3_5",
         "neos-3402454-bohle", "ns1760995", "neos-5114902-kasavu", "n3div36", "highschool1-aigio", "ex10", "supportcase12",
         "eilA101-2", "supportcase6", "nursesched-medium-hint03"]
TL = 60
name = sys.argv[1]
probs = sys.argv[2:] or PROBS
OUT = D / f"res_{name}.jsonl"
LOG = D / "logs" / name
LOG.mkdir(parents=True, exist_ok=True)
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l); done.add((r["problem"], r["threads"]))
for p in probs:
    for th in (1, 4):
        if (p, th) in done:
            continue
        mps = rb.fetch(p, WT / ".miplib_cache")
        env = dict(os.environ)
        env.update({"ENOMOTO_MIP_THREADS": str(th), "ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_LOG": "1"})
        t0 = time.time()
        err = ""
        try:
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", str(th)],
                                cwd=WT, env=env, capture_output=True, text=True, timeout=TL + 300)
            res = [l for l in pr.stdout.splitlines() if l.startswith("{")]
            result = json.loads(res[-1]) if res else {"status": "crash"}
            err = pr.stderr
        except subprocess.TimeoutExpired as e:
            result = {"status": "killed"}
            err = (e.stderr or b"").decode(errors="replace") if isinstance(e.stderr, bytes) else (e.stderr or "")
        with gzip.open(LOG / f"{p}_t{th}.log.gz", "wt") as f:
            f.write(err)
        result.pop("trace", None)
        row = {"problem": p, "threads": th, "tl": TL, "wall": round(time.time() - t0, 1), "result": result,
               "env": {k: v for k, v in os.environ.items() if k.startswith("ENOMOTO_")}}
        with open(OUT, "a") as f:
            f.write(json.dumps(row) + "\n")
        t = result.get("time")
        print(p, th, result.get("status"), t, None if t is None else round(t - TL, 1), result.get("objective"), row["wall"], flush=True)
