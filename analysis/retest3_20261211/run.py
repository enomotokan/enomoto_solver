"""RETEST3 (analysis/retest3_20261211) の計測: python analysis/retest3_20261211/run.py <名前> <スレッド> <種,...> <秒> <腕,...> [問題,... | all]
- 腕は CFGS の名前 (def・prb・imp・acf・all)。ENOMOTO_ の環境変数は全部外してから腕の印だけ入れる。
- 問題は既定 (all) で P58 (analysis/cbcimpl_20261029/probs.py) ∪ lcgproof (analysis/lcgproof_20261207/picked.json) と、
  ACFIX が前に効いた satellites2-40・satellites2-60-fs (analysis/highsonly_20261123)。
- (問題, 種) ごとに腕を続けて解き (順は問題ごとにずらす)、res_<名前>.jsonl に 1 行ずつ足す。同じ (問題, 腕, 種) があれば飛ばす (止まっても続きから)。
- ACFIX の腕は `dt` (d: 双対で固定する形、t: 働いたら `ACFIXD_TRACE` の 1 行を出すだけで解き方は変えない)。その行の数と固定の数を行に残す。
- 解き方は lcgtree の run.py と同じ (scripts/run_miplib_benchmark.py --worker-ours、ENOMOTO_T_MIP_SEED)。版は行の src (作業木の HEAD)。"""
import json, os, re, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts")); sys.path.insert(0, str(WT / "analysis/cbcimpl_20261029"))
import run_miplib_benchmark as rb  # noqa: E402
import probs as _p58  # noqa: E402
ACF = {"ENOMOTO_MIP_HO4_ACFIX": "dt"}
CFGS = {
    "def": {},
    "prb": {"ENOMOTO_MIP_PRBDUAL": "1"},
    "imp": {"ENOMOTO_MIP_IMPLAGG": "1"},
    "acf": dict(ACF),
    "all": {"ENOMOTO_MIP_PRBDUAL": "1", "ENOMOTO_MIP_IMPLAGG": "1", **ACF},
}
LP = [r["problem"] for r in json.loads((WT / "analysis/lcgproof_20261207/picked.json").read_text())["picked"]]
ALL = list(_p58.PROBS) + [p for p in LP if p not in _p58.PROBS] + ["satellites2-40", "satellites2-60-fs"]
name, th, tl = sys.argv[1], sys.argv[2], float(sys.argv[4])
seeds = [int(s) for s in sys.argv[3].split(",")]
cfgs = sys.argv[5].split(",")
probs = ALL if len(sys.argv) < 7 or sys.argv[6] == "all" else sys.argv[6].split(",")
# 版: import される enomoto_solver がこの作業木の中か、src に手を入れていないか
cur = subprocess.run([sys.executable, "-c", "import enomoto_solver as e; print(e.__file__)"], capture_output=True, text=True, cwd="/").stdout.strip()
if not cur.startswith(str(WT)):
    sys.exit(f"import される enomoto_solver ({cur}) がこの作業木 ({WT}) の中にない。PYTHONPATH={WT}/python で回す")
if subprocess.run(["git", "-C", str(WT), "diff", "--quiet", "HEAD", "--", "src"]).returncode != 0:
    sys.exit("作業木の src に変更がある")
SRC = subprocess.run(["git", "-C", str(WT), "log", "-1", "--format=%h", "--abbrev=9", "--", "src"], capture_output=True, text=True).stdout.strip()
print("版 (src):", SRC, cur, flush=True)
OUT = D / f"res_{name}.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l); done.add((r["problem"], r["cfg"], r["seed"]))
TR = re.compile(r"ACFIXD_TRACE .*fixed (\d+) tightened (\d+)")
for i, p in enumerate(probs):
    mps = rb.fetch(p, WT / ".miplib_cache")
    for seed in seeds:
        order = cfgs[(i + seed) % len(cfgs):] + cfgs[:(i + seed) % len(cfgs)]
        for c in order:
            if (p, c, seed) in done: continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(CFGS[c]); env["ENOMOTO_MIP_THREADS"] = th; env["ENOMOTO_T_MIP_SEED"] = str(seed)
            t0 = time.time()
            acf = [0, 0, 0]  # (働いた回数, 固定, 締めた境界)
            with tempfile.TemporaryFile("w+") as ef:
                try:
                    pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", th],
                                        cwd=WT, env=env, stdout=subprocess.PIPE, stderr=ef, text=True, timeout=tl + 300)
                    out = pr.stdout
                except subprocess.TimeoutExpired:
                    out = ""
                ef.seek(0)
                for l in ef:
                    m = TR.search(l)
                    if m:
                        acf[0] += 1; acf[1] += int(m.group(1)); acf[2] += int(m.group(2))
            try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
            except Exception: res = {"status": "crash"}  # noqa: BLE001
            with open(OUT, "a") as f:
                f.write(json.dumps({"problem": p, "th": th, "cfg": c, "seed": seed, "tl": tl, "src": SRC, "status": res.get("status"), "time": res.get("time"),
                                    "nodes": res.get("nodes"), "obj": res.get("objective"), "bound": res.get("bound"), "wall": round(time.time() - t0, 2), "acfix": acf}) + "\n")
