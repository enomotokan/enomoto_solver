"""rel240 の 240 問で、目的の刻み・格子を数える: python objlat_scan.py [問題 ...] → objlat.jsonl に 1 行ずつ足す (再開できる)。
当方の worker を `ENOMOTO_MIP_OBJLAT_DIAG=1 ENOMOTO_MIP_OBJSTEP_DEC=1` で 1 スレッドで回し、前処理の後の `OBJLAT_DIAG {...}` の 1 行
(表の形の刻み `step` (10 進の試作つき)、格子 `lat_s`、Hermite 標準形の格子 `hnf_s`・`hnf_base`・`hnf_secs`) を取ってすぐ終える。
同じ問題を試作なし (`dec` なし) でも回し、表の形だけの刻み・格子も取る (2 回目の行は `nodec` に入れる)。1 回 300 秒まで。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
OUT = D / "objlat.jsonl"
probs = sys.argv[1:] or json.loads((WT / "analysis/rel240_20261202/problems.json").read_text())["all"]
done = {json.loads(l)["problem"] for l in OUT.read_text().splitlines() if l.strip()} if OUT.exists() else set()


def diag(mps, dec):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_OBJLAT_DIAG="1")
    if dec:
        env["ENOMOTO_MIP_OBJSTEP_DEC"] = "1"
    t0 = time.time()
    try:
        p = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "300", "--threads", "1"],
                           cwd=WT, env=env, capture_output=True, text=True, timeout=400)
        out = p.stderr + p.stdout
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "wall": round(time.time() - t0, 1)}
    for l in out.splitlines():
        if l.startswith("OBJLAT_DIAG "):
            r = json.loads(l[12:]); r["wall"] = round(time.time() - t0, 1); return r
    # 前処理で解き終えた・成分に分けた道など、診断の行が出ない
    st = [l for l in out.splitlines() if l.startswith("{")]
    return {"status": "no_line", "wall": round(time.time() - t0, 1), "result": st[-1][:200] if st else out[-200:]}


for p in probs:
    if p in done:
        continue
    try:
        mps = rb.fetch(p, WT / ".miplib_cache")
    except Exception as e:  # noqa: BLE001
        with open(OUT, "a") as f:
            f.write(json.dumps({"problem": p, "fetch_error": str(e)[:200]}) + "\n")
        continue
    r = {"problem": p, "dec": diag(mps, True), "nodec": diag(mps, False)}
    with open(OUT, "a") as f:
        f.write(json.dumps(r) + "\n")
    print(p, r["dec"].get("hnf_s"), r["dec"].get("step"), r["nodec"].get("lat_s"), r["dec"].get("hnf_secs"), flush=True)
