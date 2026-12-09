"""試作 `ENOMOTO_MIP_LINLEARN` の計測 (HEAD5 の依頼、2026-12-07): python analysis/linlearn_20261207/run.py <スレッド数> [種...] [-- 腕...]
9 問 × 腕 (既定・既定+学び・PRELCG=A・A+学び・A+学び (目的の行からも)。段 2 の腕は ARMS の def_c・A_c・A_cn、段 3 は def_d・A_d・A_de) を、上限 300 秒で順に解く。
→ res.jsonl に 1 行ずつ足す (途中から再開できる)。標準エラーの `LINLEARN:` の行を足し合わせて数えに入れる。"""
import json, os, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
PROBS = ["bnatt400", "bnatt500", "chromaticindex512-7", "chromaticindex1024-7", "10teams", "misc07", "timtab1", "mzzv42z", "noswot"]
ARMS = {
    "def": {},
    "def_ll": {"ENOMOTO_MIP_LINLEARN": "1"},
    "A": {"ENOMOTO_MIP_PRELCG": "A"},
    "A_ll": {"ENOMOTO_MIP_PRELCG": "A", "ENOMOTO_MIP_LINLEARN": "1"},
    "A_llo": {"ENOMOTO_MIP_PRELCG": "A", "ENOMOTO_MIP_LINLEARN": "1o"},
    # 段 2 (衝突を線形の制約のままでも解析する。c: 足した後に c-MIR、成果で溜めに入れる。n: 足した後の c-MIR なし)
    "def_c": {"ENOMOTO_MIP_LINLEARN": "1c"},
    "A_c": {"ENOMOTO_MIP_PRELCG": "A", "ENOMOTO_MIP_LINLEARN": "1c"},
    "A_cn": {"ENOMOTO_MIP_PRELCG": "A", "ENOMOTO_MIP_LINLEARN": "1cn"},
    "def_d": {"ENOMOTO_MIP_LINLEARN": "1cd"},
    "A_d": {"ENOMOTO_MIP_PRELCG": "A", "ENOMOTO_MIP_LINLEARN": "1cd"},
    "A_de": {"ENOMOTO_MIP_PRELCG": "A", "ENOMOTO_MIP_LINLEARN": "1cde"},
}
TL = 300
args = sys.argv[1:]
arms = ["def", "def_ll", "A", "A_ll", "A_llo"]  # 段 1 の腕 (段 2 の腕は `-- def_c A_c A_cn` で選ぶ)
if "--" in args:
    i = args.index("--"); arms = args[i + 1:]; args = args[:i]
threads = int(args[0]); seeds = [int(s) for s in args[1:]] or [1, 2]
OUT = D / "res.jsonl"
done = {(r["prob"], r["arm"], r["threads"], r["seed"]) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()
commit = subprocess.run(["git", "rev-parse", "--short=9", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
KEYS = ["tried", "obj", "learned", "fallback", "start", "conflicts", "tightened", "used_rows", "removed", "dup", "live", "checks", "idle", "skip"]
for prob in PROBS:
    for seed in seeds:
        for arm in arms:
            if (prob, arm, threads, seed) in done: continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update({"ENOMOTO_MIP_THREADS": str(threads), "ENOMOTO_T_MIP_SEED": str(seed), **ARMS[arm]})
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / f".miplib_cache/{prob}.mps"), "--time-limit", str(TL), "--threads", str(threads)],
                                cwd=WT, env=env, capture_output=True, text=True, timeout=TL * 3 + 300)
            try: res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
            except Exception: res = {"status": "crash"}  # noqa: BLE001
            res.pop("trace", None)
            ll = dict.fromkeys(KEYS, 0); nl = 0
            for line in pr.stderr.splitlines():
                if line.startswith("LINLEARN: "):
                    nl += 1
                    nums = [int(x) for x in re.findall(r"-?\d+", line)]
                    for k, v in zip(KEYS, nums): ll[k] += v
            ll["engines"] = nl
            # 段 2 の数え (`LINLEARN2:` の行の、名前と数の組を足し合わせる)
            l2 = {}
            for line in pr.stderr.splitlines():
                if line.startswith("LINLEARN2: "):
                    t = line.split()[1:]
                    for k, v in zip(t[0::2], t[1::2]):
                        l2[k] = l2.get(k, 0) + int(v)
            if l2:
                ll["s2"] = l2
            with open(OUT, "a") as f:
                f.write(json.dumps({"prob": prob, "arm": arm, "threads": threads, "seed": seed, "env": ARMS[arm], "result": res, "linlearn": ll, "commit": commit}) + "\n")
            print(prob, arm, threads, seed, res.get("status"), res.get("time"), res.get("nodes"), ll["tried"], ll["learned"], ll["conflicts"], ll["tightened"], flush=True)
