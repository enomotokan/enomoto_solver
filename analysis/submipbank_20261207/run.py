"""試作 ENOMOTO_MIP_SUBMIPBANK (sub-MIP の手数を成果で配る) を型 A の問題 (analysis/stuck240_20261207 の 3.2 節) で既定と比べる:
python run.py [秒 (既定 600)] [組 (既定 A13)] [設定の名前=環境 ...]
- 組 A13: HiGHS が最後の解を sub-MIP で見つけた型 A の 13 問 (stuck240 の src.txt の L)。
- 順: (1T 種 1) → (1T 種 2) → (4T 種 1) → (4T 種 2)。各段で問題ごとに def と試作を続けて解き、問題ごとに順を入れ替える。
- 結果は res.jsonl に 1 行ずつ (同じ (問題, 設定, 種) は飛ばすので、止めても同じコマンドで続きから回る)。
  行には暫定解の履歴 (ログの new incumbent の (秒, 値)) と SUBMIPBANK のまとめの行を入れる。
- ログは logs/ (gzip、コミットしない)。"""
import gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
(D / "logs").mkdir(exist_ok=True)
TL = float(sys.argv[1]) if len(sys.argv) > 1 else 600.0
SET = sys.argv[2] if len(sys.argv) > 2 else "A13"
SETS = {
    "A13": ["pg", "h80x6320d", "nursesched-sprint02", "neos-1582420", "neos-933966", "unitcal_7", "net12", "rmatr200-p5",
            "neos-3216931-puriri", "satellites2-60-fs", "tbfp-network", "nexp-150-20-8-5", "cmflsp50-24-8-8"],
}
PROBS = SETS[SET]
CFS = {"def": {}, "smb": {"ENOMOTO_MIP_SUBMIPBANK": "1"}}
for a in sys.argv[3:]:
    k, v = a.split("=", 1)
    CFS[k] = dict(x.split(":", 1) for x in v.split(",")) if v else {}
OUT = D / "res.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        if r["result"].get("status") != "crash":
            done.add((r["problem"], r["cfg"], r["seed"]))
commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
INC = re.compile(r"^MIP: new incumbent (\S+) at node \d+ \(([\d.]+)s\)")
SMB = re.compile(r"^MIP: SUBMIPBANK: (.*)")
names = list(CFS)
for th, seed in ((1, 1), (1, 2), (4, 1), (4, 2)):
    for i, p in enumerate(PROBS):
        k = (i + seed + th) % len(names)
        for lb in names[k:] + names[:k]:
            c = f"{lb}_t{th}"
            if (p, c, seed) in done:
                continue
            env = {kk: v for kk, v in os.environ.items() if not kk.startswith("ENOMOTO_")}
            env.update(ENOMOTO_MIP_THREADS=str(th), ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_LOG="1")
            env.update(CFS[lb])
            log = D / "logs" / f"{p}_{c}_s{seed}.log"
            t0 = time.time()
            try:
                with open(log, "w") as f:
                    pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"),
                                         "--time-limit", str(int(TL)), "--threads", str(th)], cwd=WT, env=env, stdout=subprocess.PIPE, stderr=f, text=True, timeout=TL + 600)
                js = [l for l in pr.stdout.splitlines() if l.startswith("{")]
                res = json.loads(js[-1]) if js else {"status": "crash", "returncode": pr.returncode}
            except subprocess.TimeoutExpired:
                res = {"status": "killed"}
            res.pop("x", None)
            txt = log.read_text(errors="replace").splitlines()
            inc = [(float(m[2]), float(m[1])) for m in map(INC.search, txt) if m]
            smb = [m[1] for m in map(SMB.search, txt) if m]
            row = {"problem": p, "cfg": c, "seed": seed, "tl": TL, "result": res, "inc": inc[-40:], "smb": smb[-1] if smb else None,
                   "wall": round(time.time() - t0, 1), "commit": commit}
            with open(OUT, "a") as f:
                f.write(json.dumps(row) + "\n")
            with open(log, "rb") as fi, gzip.open(str(log) + ".gz", "wb") as fo:
                fo.write(fi.read())
            log.unlink()
            print(p, c, seed, res.get("status"), res.get("objective"), res.get("time"), flush=True)
print("ALLDONE", flush=True)
