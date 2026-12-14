"""LCG の 1 回ごとの壁時計の秒と数を集める (LCGTKX の重みの当てはめ用): python analysis/worse_primal_20261211/collect2.py 名前 秒 [並べる数] [環境変数=値 ...]
P58 (analysis/lcggain_20261208/p58.json)・lcgproof の 19 問 (picked.json)・節の長い 3 問 (bab2・neos-2075418-temuka・s250r10) と LCG で遅い 2 問 (ex10・qap10) を、1 スレッド・種 1・
ENOMOTO_MIP_LCGTKX=1・診断 ENOMOTO_MIP_LCGTK_DIAG=2 で 1 回ずつ解き、標準エラーの LCGTK2: の行を lcgtk2_<名前>.jsonl に 1 問 1 行で残す
({problem, status, time, calls: [[wall, ticks, extra, conflicts, learned, lits, raw[9], lx[13]], ...]})。analysis/det1t_20261208/collect.py の形。"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
name, tl = sys.argv[1], sys.argv[2]
par = int(sys.argv[3]) if len(sys.argv) > 3 and "=" not in sys.argv[3] else 1
extra = dict(a.split("=", 1) for a in sys.argv[3:] if "=" in a)
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
P19 = [p["problem"] for p in json.loads((WT / "analysis/lcggain_20261208/picked.json").read_text())["picked"]]
HEAVY = ["bab2", "neos-2075418-temuka", "s250r10", "ex10", "qap10", "n2seq36q"]  # ex10・qap10 は HEAD5 の確かめ用 (LCG で nolcg の 2.5〜3.5 倍遅い)
PROBS = HEAVY + P58 + [p for p in P19 if p not in P58 and p not in HEAVY]
OUT = D / f"lcgtk2_{name}.jsonl"
done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()
pat = re.compile(r"LCGTK2: (?:thr \S+ )?wall ([0-9.e-]+) ticks ([0-9.e+-]+) extra (\d) conflicts (\d+) learned (\d+) lits (\d+) raw \[([0-9, ]*)\] lx \[([0-9, ]*)\]")
for p in PROBS:
    rb.fetch(p, WT / ".miplib_cache")


def run(p):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LCGTKX="1", ENOMOTO_MIP_LCGTK_DIAG="2")
    env.update(extra)
    try:
        r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", tl, "--threads", "1"],
                           cwd=WT, env=env, capture_output=True, text=True, timeout=float(tl) * 4 + 300)
        res = json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1])
    except Exception as e:  # noqa: BLE001
        res = {"status": f"error {str(e)[:80]}", "time": None}; r = None
    calls = []
    for m in pat.finditer(r.stderr if r else ""):
        calls.append([float(m[1]), float(m[2]), int(m[3]), int(m[4]), int(m[5]), int(m[6]),
                      [int(x) for x in m[7].split(",")], [int(x) for x in m[8].split(",")]])
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "status": res.get("status"), "time": res.get("time"), "calls": calls}) + "\n")
    print(p, res.get("status"), len(calls), round(sum(c[0] for c in calls), 2), flush=True)


with ThreadPoolExecutor(par) as ex:
    list(ex.map(run, [p for p in PROBS if p not in done]))
