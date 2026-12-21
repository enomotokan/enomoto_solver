"""試作 ENOMOTO_MIP_PRBEXT=1 (PRELCG P の上限を得で延ばす、analysis/roottime_20261221 の 8 節。旧名 PRBGAIN は prelcg.rs の古い試作と同名だったので改名) を P58 (MIPLIB の 58 問、analysis/cbcimpl_20261029/probs.py) で
既定と比べ、悪くならないかを見る (slow_coll_20261219/p58_subouter/wide.py の写し、600 秒・種 1)。
使い方 (リポジトリの根から): python3 analysis/roottime_20261221/p58/wide_pg.py [秒 (既定 600)] [スレッド数 (既定 1)] [範囲 lo:hi (既定は全部)] [出力の接尾辞]
- 範囲は PROBS の番号 (Python の切り出しと同じ、hi は含まない)。台を分けるときに使う (例: 54:58 を別の台で、接尾辞 _g なら wide_t1_g.jsonl)。
- 腕は def (既定) と px (`ENOMOTO_MIP_PRBEXT=1`)。同じ問題の 2 回は同じ機械で続けて解き、問題ごとに順を入れ替える。旧名の腕 pg の結果 (wide_t*_pg*.jsonl) は古い試作も入った測り。
- 結果は wide_t<スレッド数>.jsonl に 1 行ずつ (同じ (問題, 設定) は飛ばすので、止めても同じコマンドで続きから回る)。
- ログは logs/ (gzip、コミットしない)。"""
import gzip, json, os, platform, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
sys.path.insert(0, str(WT / "analysis" / "cbcimpl_20261029"))
from probs import PROBS  # noqa: E402
(D / "logs").mkdir(exist_ok=True)
TL = float(sys.argv[1]) if len(sys.argv) > 1 else 600.0
TH = int(sys.argv[2]) if len(sys.argv) > 2 else 1
SEED = 1
LO, HI = (int(v) for v in sys.argv[3].split(":")) if len(sys.argv) > 3 else (0, None)
OUT = D / f"wide_t{TH}{sys.argv[4] if len(sys.argv) > 4 else ''}.jsonl"
CF = ["def", "px"]
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        if r["result"].get("status") != "crash":
            done.add((r["problem"], r["cfg"]))
commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
host = platform.node()
for i, p in enumerate(PROBS):
    if i < LO or (HI is not None and i >= HI):
        continue
    order = CF if i % 2 == 0 else CF[::-1]
    for lb in order:
        c = f"{lb}_t{TH}"
        if (p, c) in done:
            continue
        env = {kk: v for kk, v in os.environ.items() if not kk.startswith("ENOMOTO_")}
        env.update(ENOMOTO_MIP_THREADS=str(TH), ENOMOTO_T_MIP_SEED=str(SEED), OPENBLAS_NUM_THREADS="1")
        if lb == "px":
            env["ENOMOTO_MIP_PRBEXT"] = "1"
        log = D / "logs" / f"w_{p}_{c}.log"
        t0 = time.time()
        try:
            with open(log, "w") as f:
                pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"),
                                     "--time-limit", str(int(TL)), "--threads", str(TH)], cwd=WT, env=env, stdout=subprocess.PIPE, stderr=f, text=True, timeout=TL + 300)
            js = [l for l in pr.stdout.splitlines() if l.startswith("{")]
            res = json.loads(js[-1]) if js else {"status": "crash", "returncode": pr.returncode}
        except subprocess.TimeoutExpired:
            res = {"status": "killed"}
        res.pop("x", None)
        res.pop("trace", None)
        row = {"problem": p, "cfg": c, "seed": SEED, "tl": TL, "result": res, "wall": round(time.time() - t0, 1), "commit": commit, "host": host}
        with open(OUT, "a") as f:
            f.write(json.dumps(row) + "\n")
        with open(log, "rb") as fi, gzip.open(str(log) + ".gz", "wb") as fo:
            fo.write(fi.read())
        log.unlink()
        print(p, c, res.get("status"), res.get("objective"), res.get("time"), flush=True)
print("ALLDONE", flush=True)
