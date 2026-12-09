"""LCG の 1 回の壁時計の秒と数を集める (重みの当てはめ用): python analysis/det1t_20261208/collect.py 名前 秒 [環境変数=値 ...]
P58 (analysis/lcggain_20261208/p58.json) と lcgproof の 19 問 (analysis/lcggain_20261208/picked.json) を、1 スレッド・種 1・
ENOMOTO_MIP_DET1T=onilk・診断 ENOMOTO_MIP_LCGTK_DIAG=1 で 1 回ずつ解き、標準エラーの LCGTK: の行を lcgtk_<名前>.jsonl に 1 問 1 行で残す
({problem, status, time, calls: [[wall, raw[9], lx[7]], ...]})。途中から続きを回せる。"""
import json, os, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
name, tl = sys.argv[1], sys.argv[2]
extra = dict(a.split("=", 1) for a in sys.argv[3:])
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
P19 = [p["problem"] for p in json.loads((WT / "analysis/lcggain_20261208/picked.json").read_text())["picked"]]
PROBS = P58 + [p for p in P19 if p not in P58]
OUT = D / f"lcgtk_{name}.jsonl"
done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()
pat = re.compile(r"LCGTK: wall ([0-9.e-]+) raw \[([0-9, ]*)\] lx \[([0-9, ]*)\]")
for p in PROBS:
    if p in done:
        continue
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_DET1T="onilk", ENOMOTO_MIP_LCGTK_DIAG="1")
    env.update(extra)
    try:
        mps = rb.fetch(p, WT / ".miplib_cache")
        r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", tl, "--threads", "1"],
                           cwd=WT, env=env, capture_output=True, text=True, timeout=float(tl) * 4 + 300)
        res = json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1])
    except Exception as e:  # noqa: BLE001
        res = {"status": f"error {str(e)[:80]}", "time": None}; r = None
    calls = []
    for l in (r.stderr.splitlines() if r else []):
        m = pat.match(l)
        if m:
            calls.append([float(m.group(1)), [int(x) for x in m.group(2).split(",")], [int(x) for x in m.group(3).split(",")]])
    rec = {"problem": p, "status": res["status"], "time": res.get("time"), "calls": calls}
    with open(OUT, "a") as f:
        f.write(json.dumps(rec) + "\n")
    print(p, res["status"], res.get("time"), len(calls), round(sum(c[0] for c in calls), 2), flush=True)
