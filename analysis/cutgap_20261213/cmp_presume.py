"""CUTSEL_PROBE_RESUME の比べ (HEAD5 の依頼 2026-12-14、cutgap 13 節): SEEDS="1 2" python analysis/cutgap_20261213/cmp_presume.py <t1|t4> [並べる数] [腕]
cmp_resume.py と同じ 73 問 × {def, presume} × 種 × 60 秒。結果は res_presume.jsonl (木に入る時刻 tree_start と、主の積分用の暫定解の時刻と値 inc も)。"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
TL = 60
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
P19 = [p["problem"] for p in json.loads((WT / "analysis/lcggain_20261208/picked.json").read_text())["picked"]]
PROBS = P58 + [p for p in P19 if p not in P58]
PROBS += [p for p in ("mik-250-20-75-4", "n3div36", "p200x1188c", "comp07-2idx", "dano3_3", "dano3_5", "neos17") if p not in PROBS]  # cutgap の型 R の 3 問と comp07-2idx、型 S の 3 問
CFG = {"def": {}, "presume": {"ENOMOTO_MIP_CUTSEL_PROBE_RESUME": "1"}}
SEEDS = os.environ.get("SEEDS", "1").split()
job, par = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 1
if len(sys.argv) > 3:  # 回す腕を絞る (例: def,nolub)
    CFG = {c: CFG[c] for c in sys.argv[3].split(",")}
th = job[1:]
OUT = D / os.environ.get("OUT", "res_presume.jsonl")  # 別のビルドで回すときは別の名前に
done = {(r["problem"], r["cfg"], r["threads"], r.get("seed", "1")) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()
COMMIT = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()


def run(key):
    p, c, sd = key
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env["PYTHONPATH"] = str(WT / "python")  # 子は作業木のソルバーを読む (site-packages の .pth が別の作業木を指す台がある、2026-12-13)
    env.update(ENOMOTO_MIP_THREADS=th, ENOMOTO_T_MIP_SEED=sd, OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_TRACE_INC="1", **CFG[c])
    t0 = time.time()
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(TL), "--threads", th],
                            cwd=WT, env=env, capture_output=True, text=True, timeout=TL * 3 + 120)
        res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
        import re
        m = re.search(r"^TRSTAT: tree start outer ([0-9.]+)", pr.stderr, re.M)
        res["tree_start"] = float(m.group(1)) if m else None
        # 主の積分用: 全体の暫定解が良くなった時刻と値 (最小化形・定数項込み、`ENOMOTO_MIP_TRACE_INC`。求解の道筋は変えない)
        res["inc"] = [[float(t), float(z)] for t, z in re.findall(r"^MIP-INC ([0-9.eE+-]+) ([0-9.eE+-]+|inf|-inf)$", pr.stderr, re.M) if z not in ("inf", "-inf")]
    except Exception:  # noqa: BLE001
        res = {"status": "crash"}
    r = {"problem": p, "cfg": c, "threads": th, "seed": sd, "result": {k: res.get(k) for k in ("status", "objective", "bound", "nodes", "time", "tree_start", "inc")}, "wall": round(time.time() - t0, 1), "commit": COMMIT}
    with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
    print(p, c, th, sd, res.get("status"), res.get("time"), flush=True)


# 手元にない MPS は MIPLIB の公開の置き場から取る (別の台で回すため)
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
for p in PROBS:
    if not (WT / ".miplib_cache" / f"{p}.mps").exists():
        rb.fetch(p, WT / ".miplib_cache")

# 読み込むソルバーが作業木のものかを確かめる (違えば止める)
_f = subprocess.run([sys.executable, "-c", "import enomoto_solver as m; print(m.__file__)"], cwd="/", env={**os.environ, "PYTHONPATH": str(WT / "python")}, capture_output=True, text=True).stdout.strip()
if not _f.startswith(str(WT)):
    sys.exit(f"cmp_presume: 読み込むソルバー {_f} が作業木 {WT} のものでない")

with ThreadPoolExecutor(par) as ex:
    list(ex.map(run, [(p, c, sd) for sd in SEEDS for p in PROBS for c in CFG if (p, c, th, sd) not in done]))
