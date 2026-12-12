"""8 節の `r` の数え: python rscan.py 問題 ... → rscan.jsonl (再開できる)。`ENOMOTO_MIP_OBJINT=hfclr` で 1 スレッド・30 秒回し、記録から
`MIP: OBJINT r:` (被約費用の固定の繰り返し・固定の前の格子の変化・固定の本数)、`MIP: OBJINT l: lattice refreshed` (固定で格子を出し直した)、
`MIP: OBJINT l: lattice` (求解の準備で格子を出した。再スタートの後にも出れば出し直している)、`restart` の行の数を取る。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
OUT = D / "rscan.jsonl"
done = {json.loads(l)["problem"] for l in OUT.read_text().splitlines() if l.strip()} if OUT.exists() else set()
for p in sys.argv[1:]:
    if p in done:
        continue
    mps = rb.fetch(p, WT / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_OBJINT="hfclr", ENOMOTO_MIP_LOG="1")
    t0 = time.time()
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "30", "--threads", "1"],
                            cwd=WT, env=env, capture_output=True, text=True, timeout=600)
        out = pr.stderr
        res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
    except Exception as e:  # noqa: BLE001
        out, res = "", {"status": f"error {e}"[:100]}
    r = {"problem": p, "status": res.get("status"), "time": res.get("time"), "wall": round(time.time() - t0, 1),
         "r": [l[16:] for l in out.splitlines() if l.startswith("MIP: OBJINT r:")],
         "l_refresh": [l[34:] for l in out.splitlines() if l.startswith("MIP: OBJINT l: lattice refreshed")],
         "l_init": [l[22:] for l in out.splitlines() if l.startswith("MIP: OBJINT l: lattice ") and "refreshed" not in l],
         "restarts": sum(1 for l in out.splitlines() if re.search(r"MIP: (root )?restart(ing)?\b", l, re.I) and "check" not in l)}
    with open(OUT, "a") as f:
        f.write(json.dumps(r) + "\n")
    print(p, r["status"], len(r["r"]), len(r["l_refresh"]), len(r["l_init"]), r["restarts"], flush=True)
