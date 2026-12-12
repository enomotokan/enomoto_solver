"""段 4 の計測 (HEAD5 の依頼、2026-12-08): python analysis/linlearn_20261207/run4.py <スレッド数> [種...] [-- 腕...]
木を開く純整数 (またはほぼ純整数) の 12 問 × 腕 (A・A_d・A_dr) を、上限 300 秒で順に解く。→ res4.jsonl に 1 行ずつ足す (途中から再開できる)。
暫定解の履歴 (診断 `ENOMOTO_MIP_TRACE_INC`、道筋は変えない) を残し、証明の時間 (最後の改善から終わりまで) を出せるようにする。
問題の選び方は README の 13 節 (rel240b・rel240c・stuck240・lcgproof の既定 1T で 10〜300 秒・ノード 1000 以上、連続の列が 16% 以下)。"""
import json, os, re, subprocess, sys, tempfile
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
PROBS = ["markshare_4_0", "mas76", "misc07", "eil33-2", "fiball", "neos-1582420", "air05", "neos-911970", "neos-3046615-murg",
         "neos5", "neos-4738912-atrato", "mcsched"]
ARMS = {
    "A": {"ENOMOTO_MIP_PRELCG": "A"},
    "A_d": {"ENOMOTO_MIP_PRELCG": "A", "ENOMOTO_MIP_LINLEARN": "1cd"},
    "A_dr": {"ENOMOTO_MIP_PRELCG": "A", "ENOMOTO_MIP_LINLEARN": "1cdr"},
}
TL = 300
args = sys.argv[1:]
arms = list(ARMS)
if "--" in args:
    i = args.index("--"); arms = args[i + 1:]; args = args[:i]
threads = int(args[0]); seeds = [int(s) for s in args[1:]] or [1, 2]
OUT = D / "res4.jsonl"
done = {(r["prob"], r["arm"], r["threads"], r["seed"]) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()
CPU = next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), "?")
commit = subprocess.run(["git", "rev-parse", "--short=9", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
KEYS = ["tried", "obj", "learned", "fallback", "start", "conflicts", "tightened", "used_rows", "removed", "dup", "live", "checks", "idle", "skip"]
for prob in PROBS:
    for seed in seeds:
        for arm in arms:
            if (prob, arm, threads, seed) in done: continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update({"ENOMOTO_MIP_THREADS": str(threads), "ENOMOTO_T_MIP_SEED": str(seed), "ENOMOTO_MIP_TRACE_INC": "1", **ARMS[arm]})
            with tempfile.TemporaryFile("w+") as ef:  # 標準エラーはファイルへ (パイプが詰まらないように)
                pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / f".miplib_cache/{prob}.mps"), "--time-limit", str(TL), "--threads", str(threads)],
                                    cwd=WT, env=env, stdout=subprocess.PIPE, stderr=ef, text=True, timeout=TL * 3 + 300)
                ef.seek(0); err = ef.read().splitlines()
            try: res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
            except Exception: res = {"status": "crash"}  # noqa: BLE001
            res.pop("trace", None)
            res["trace"] = [[float(t), float(z)] for _, t, z in (l.split() for l in err if l.startswith("MIP-INC ") and len(l.split()) == 3)]
            ll = dict.fromkeys(KEYS, 0); nl = 0
            for line in err:
                if line.startswith("LINLEARN: "):
                    nl += 1
                    for k, v in zip(KEYS, [int(x) for x in re.findall(r"-?\d+", line)]): ll[k] += v
            ll["engines"] = nl
            l2 = {}
            for line in err:
                if line.startswith("LINLEARN2: "):
                    t = line.split()[1:]
                    for k, v in zip(t[0::2], t[1::2]): l2[k] = l2.get(k, 0) + int(v)
            if l2: ll["s2"] = l2
            with open(OUT, "a") as f:
                f.write(json.dumps({"prob": prob, "arm": arm, "threads": threads, "seed": seed, "env": ARMS[arm], "result": res, "linlearn": ll, "commit": commit, "cpu": CPU}) + "\n")
            q = res; print(prob, arm, threads, seed, q.get("status"), q.get("time"), q.get("nodes"), ll["conflicts"], ll["used_rows"], flush=True)
