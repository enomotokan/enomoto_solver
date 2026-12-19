"""試作 `ENOMOTO_SIMPLEX_HARRIS_D` の比べ (README の 11・12 節): python analysis/rootlp_iter_20261211/cmph.py <p58|M> <スレッド数> [並べる数] [秒] [腕,腕]
腕は def・hd (`HARRIS_D=1`)・hds (`HARRIS_D=s`)・abs (`ENOMOTO_SIMPLEX_BFRT_ABS=1`)・impabs (abs + `ENOMOTO_MIP_ROOTLP_SCALE_IMPROVE=1`)・def2 (既定の 2 回目、1T の決定性の確かめ用)。既定は def,hd (結果は res_cmph_<組>_t<スレッド数>.jsonl)。ほかの組なら結果は res_cmph_<組>_t<スレッド数>_<腕を _ でつないだもの>.jsonl。
{def, hd (`ENOMOTO_SIMPLEX_HARRIS_D=1`)} × 種 1。p58 = P58 (analysis/lcggain_20261208/p58.json) と lcgproof の 19 問 (picked.json) の和、既定 60 秒。
M = Mittelmann の 48 問 (analysis/cand1116_20261115/res_M_s*.jsonl の問題)、既定 120 秒 (根の LP の秒を見るため。根の LP が終わらなければ `stopped`)。
`ENOMOTO_MIP_LOG=1` (行を出すだけ) で最初の根の LP の行 (反復・秒)・手間 (`root LP work`) を拾う。同じ問題の 2 つの腕は続けて同じ台で解く。
結果は res_cmph_<組>_t<スレッド数>.jsonl (途中から再開できる)。始めに、入っている enomoto_solver の版が HARRIS_D を含むかを確かめる。"""
import glob, json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
SET, th = sys.argv[1], sys.argv[2]
par = int(sys.argv[3]) if len(sys.argv) > 3 else 1
TL = int(sys.argv[4]) if len(sys.argv) > 4 else (60 if SET == "p58" else 120)
if SET == "p58":
    P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
    P19 = [p["problem"] for p in json.loads((WT / "analysis/lcggain_20261208/picked.json").read_text())["picked"]]
    PROBS = P58 + [p for p in P19 if p not in P58]
else:
    PROBS = sorted({json.loads(l)["problem"] for f in glob.glob(str(WT / "analysis/cand1116_20261115/res_M_s*.jsonl")) for l in open(f) if l.strip()})
ALL = {"def": {}, "def2": {}, "hd": {"ENOMOTO_SIMPLEX_HARRIS_D": "1"}, "hds": {"ENOMOTO_SIMPLEX_HARRIS_D": "s"}, "abs": {"ENOMOTO_SIMPLEX_BFRT_ABS": "1"},
       "impabs": {"ENOMOTO_SIMPLEX_BFRT_ABS": "1", "ENOMOTO_MIP_ROOTLP_SCALE_IMPROVE": "1"}}
ARMS = sys.argv[5].split(",") if len(sys.argv) > 5 else ["def", "hd"]
CFG = {a: ALL[a] for a in ARMS}
OUT = D / (f"res_cmph_{SET}_t{th}.jsonl" if ARMS == ["def", "hd"] else f"res_cmph_{SET}_t{th}_{'_'.join(ARMS)}.jsonl")
done = {(r["problem"], r["cfg"]) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()
COMMIT = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
for a, key in (("hds", "harris_d_tolerant"), ("hd", "harris_d_on"), ("abs", "bfrt_abs_on"), ("impabs", "bfrt_abs_on")):
    if a in ARMS and subprocess.run(["git", "-C", str(WT), "grep", "-q", key, "--", "src"]).returncode != 0:
        sys.exit(f"この作業木の src に腕 {a} の印 ({key}) がない。先端に合わせてビルドし直す")
print("版", COMMIT, "組", SET, "問題", len(PROBS), "スレッド", th, "並べ", par, "秒", TL, flush=True)


def run(p):
    for attempt in range(5):
        try:
            mps = rb.fetch(p, WT / ".miplib_cache"); break
        except Exception as e:  # noqa: BLE001
            err = e; time.sleep(30)
    else:
        with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "cfg": "def", "threads": th, "result": {"status": "fetch_error", "error": str(err)[:200]}}) + "\n")
        return
    for c in CFG:
        if (p, c) in done: continue
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(ENOMOTO_MIP_THREADS=th, ENOMOTO_T_MIP_SEED="1", OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", **CFG[c])
        t0 = time.time(); root = None
        try:
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", th],
                                cwd=WT, env=env, capture_output=True, text=True, timeout=TL * 3 + 300)
            res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
            for l in pr.stderr.splitlines():
                if root is None and l.startswith("MIP: root LP ") and " iters, " in l:
                    w = l.split("(")[-1].rstrip(")").split()
                    root = {"iters": int(w[0]), "secs": float(w[2].rstrip("s)"))}
                elif root is None and l.startswith("MIP: root LP stopped"):
                    root = {"stopped": True}
                elif root is not None and "work" not in root and l.startswith("MIP: root LP work:"):
                    root["work"] = float(l.split()[4])
        except Exception:  # noqa: BLE001
            res = {"status": "crash"}
        r = {"problem": p, "cfg": c, "threads": th, "tl": TL, "result": {k: res.get(k) for k in ("status", "objective", "bound", "nodes", "time")}, "root": root,
             "wall": round(time.time() - t0, 1), "commit": COMMIT}
        with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
        print(p, c, th, res.get("status"), res.get("time"), root, flush=True)


with ThreadPoolExecutor(par) as ex:
    list(ex.map(run, PROBS))
