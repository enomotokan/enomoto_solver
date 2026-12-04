"""rel240 の 240 問の数え直し (8 節): python objlat_scan2.py [問題 ...] → objlat2.jsonl (再開できる)。1 問につき 2 回、1 スレッド:
- A: 既定 + `ENOMOTO_MIP_OBJLAT_DIAG=1`。前処理の HNF の行 (`HNFPRE: round k ...` の合同式・固定・諦めた成分の数) の基準と、刻み・格子の診断。
- B: `ENOMOTO_MIP_OBJINT=hfcl` + 診断。前処理の HNF に目的の行を足したときの同じ行 (A と同じか)、前処理の登録が引けたか
  (`hnf_cached_s`)、暗黙の整数を入れたときの刻み (`hnf_p_s` 主の側、`hnf_d_s` 双対の側、`OBJLAT_DIAG2`)。
診断の行を出したところでプロセスを終える。1 回 300 秒まで。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
OUT = D / "objlat2.jsonl"
probs = sys.argv[1:] or json.loads((WT / "analysis/rel240_20261202/problems.json").read_text())["all"]
done = {json.loads(l)["problem"] for l in OUT.read_text().splitlines() if l.strip()} if OUT.exists() else set()
HNF = re.compile(r"HNFPRE: round (\d+) eq \d+ int_eq \d+ rat_skip \d+ comps (\d+) done (\d+) gave_up (\d+) cols \d+ rank \d+ fixes (\d+) congs (\d+)")


def diag(mps, extra):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_OBJLAT_DIAG="1", **extra)
    t0 = time.time()
    try:
        p = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "300", "--threads", "1"],
                           cwd=WT, env=env, capture_output=True, text=True, timeout=400)
        out = p.stderr + p.stdout
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "wall": round(time.time() - t0, 1)}
    r = {"wall": round(time.time() - t0, 1), "hnfpre": [list(map(int, m.groups())) for m in HNF.finditer(out)]}
    for l in out.splitlines():
        if l.startswith("OBJLAT_DIAG2 "):
            r["d2"] = json.loads(l[13:])
        elif l.startswith("OBJLAT_DIAG "):
            r["d"] = json.loads(l[12:])
    if "d" not in r:
        r["status"] = "no_line"
    return r


for p in probs:
    if p in done:
        continue
    try:
        mps = rb.fetch(p, WT / ".miplib_cache")
    except Exception as e:  # noqa: BLE001
        with open(OUT, "a") as f:
            f.write(json.dumps({"problem": p, "fetch_error": str(e)[:200]}) + "\n")
        continue
    r = {"problem": p, "A": diag(mps, {}), "B": diag(mps, {"ENOMOTO_MIP_OBJINT": "hfcl"})}
    with open(OUT, "a") as f:
        f.write(json.dumps(r) + "\n")
    print(p, r["A"].get("hnfpre"), r["B"].get("hnfpre"), r["B"].get("d2"), flush=True)
