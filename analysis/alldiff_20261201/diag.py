"""割り当ての構造の診断 (段階 1): python analysis/alldiff_20261201/diag.py [--set P|240|all] [--out diag.jsonl] [--tl 600]

各問題を ENOMOTO_MIP_ALLDIFF_DIAG=s (1 スレッド) で解き始め、根の直前 (solve_with の頭) の診断の行 (src/mip/alldiff.rs の diag) を拾って
1 問 1 行で書き、そこでプロセスを終える (分枝限定法は回さない)。止めても同じコマンドで続きから回る (同じ問題は飛ばす)。
問題: P = analysis/cbcimpl_20261029/probs.py の 58 問、240 = analysis/combo3_20261126/s2/problems.json の all。
キャッシュ (.miplib_cache) に無い問題は取ってきて、回した後に消す (容量が少ないため)。"""
import argparse, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts")); sys.path.insert(0, str(WT / "analysis/cbcimpl_20261029"))
import run_miplib_benchmark as rb  # noqa: E402
from probs import PROBS  # noqa: E402
ap = argparse.ArgumentParser()
ap.add_argument("--set", default="all"); ap.add_argument("--out", default=str(D / "diag.jsonl")); ap.add_argument("--tl", type=float, default=600)
a = ap.parse_args()
P240 = json.loads((WT / "analysis/combo3_20261126/s2/problems.json").read_text())["all"]
probs = {"P": list(PROBS), "240": list(P240), "all": sorted(set(PROBS) | set(P240))}[a.set]
OUT = Path(a.out)
done = {json.loads(l)["problem"] for l in (OUT.read_text().splitlines() if OUT.exists() else []) if l.strip()}
KEYS = ["structs", "rows", "eq", "edges", "cols", "free_int", "row_fix", "row_fix_all", "row_inf", "alone_fix", "alone_inf",
        "both_fix", "both_fix_all", "by_regin", "rounds", "reg_inf", "t_detect", "t_alone", "t_regin"]
PAT = re.compile(r"alldiff diag \(restart \d+\): structs (\d+) rows (\d+) \(eq (\d+)\) edges (\d+) cols (\d+) biggest (\d+)x(\d+) \((\d+) edges\) \| free int cols (\d+) \| "
                 r"rowprop fix (\d+) \(all (\d+)\) infeas (\w+) \| regin alone fix (\d+) infeas (\w+) \| regin\+rowprop fix (\d+) \(all (\d+)\) by regin (\d+) rounds (\d+) infeas (\w+) \| "
                 r"detect ([\d.]+)s alone ([\d.]+)s regin ([\d.]+)s")
def conv(v):
    if v in ("true", "false"): return v == "true"
    return float(v) if "." in v else int(v)
for p in probs:
    if p in done: continue
    cached = (WT / ".miplib_cache" / f"{p}.mps").exists()
    try: mps = rb.fetch(p, WT / ".miplib_cache")
    except Exception as e:  # noqa: BLE001
        with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "error": f"fetch: {str(e)[:200]}"}, ensure_ascii=False) + "\n")
        continue
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_ALLDIFF_DIAG": "s", "ENOMOTO_MIP_THREADS": "1"})
    t0 = time.time()
    try:
        r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(a.tl), "--threads", "1"],
                           cwd=WT, env=env, capture_output=True, text=True, timeout=a.tl + 300)
        err, rc = r.stderr, r.returncode
    except subprocess.TimeoutExpired as e:
        err, rc = (e.stderr or b"").decode() if isinstance(e.stderr, bytes) else (e.stderr or ""), "timeout"
    wall = round(time.time() - t0, 1)
    m = PAT.search(err)
    row = {"problem": p, "wall": wall, "rc": rc}
    if m:
        g = [conv(x) for x in m.groups()]
        row.update(dict(zip(KEYS[:5], g[:5]))); row["biggest"] = g[5:8]; row.update(dict(zip(KEYS[5:], g[8:])))
    else:
        row["no_line"] = True; row["tail"] = err.strip().splitlines()[-3:] if err.strip() else []
    with open(OUT, "a") as f: f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(p, row.get("structs"), row.get("both_fix"), row.get("row_fix"), wall, flush=True)
    if not cached:
        mps.unlink(missing_ok=True)
