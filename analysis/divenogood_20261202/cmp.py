"""ENOMOTO_MIP_DIVENOGOOD の前後比べ: ダイビングがよく失敗する問題 (scan.jsonl の上位) を {def, dng (=1)} × {1, 4 スレッド}・種 1・60 秒で解き、
状態・目的値・下界・ノード・秒と `MIP: DIVENOGOOD` の行を res_cmp.jsonl に書く (途中から再開できる。ソルバーは同時に 1 つ)。
python cmp.py [TL (既定 60)]"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
PROBS = ["timtab1", "supportcase26", "neos17", "pk1", "noswot", "rout", "misc07", "blend2"]
CFGS = {"def": {}, "dng": {"ENOMOTO_MIP_DIVENOGOOD": "1"}}
TL = sys.argv[1] if len(sys.argv) > 1 else "60"
OUT = D / "res_cmp.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l); done.add((r["problem"], r["cfg"], r["threads"]))
for th in ("1", "4"):
    for p in PROBS:
        mps = rb.fetch(p, WT / ".miplib_cache")
        for c, extra in CFGS.items():
            if (p, c, int(th)) in done:
                continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update({"ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_THREADS": th, "ENOMOTO_T_MIP_SEED": "1"})
            env.update(extra)
            t0 = time.time()
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", TL, "--threads", th],
                                cwd=WT, env=env, capture_output=True, text=True, timeout=float(TL) + 300)
            try:
                res = json.loads(pr.stdout.strip().splitlines()[-1])
                res = {k: res.get(k) for k in ("status", "objective", "bound", "time", "nodes")}
            except Exception:
                res = None
            line = next((l.strip() for l in pr.stderr.splitlines() if "DIVENOGOOD" in l), "")
            r = {"problem": p, "cfg": c, "threads": int(th), "seed": 1, "tl": int(TL), "result": res, "dng": [int(x) for x in re.findall(r"\b(\d+)\b", line)], "wall": round(time.time() - t0, 1)}
            with OUT.open("a") as f:
                f.write(json.dumps(r) + "\n")
            print(p, c, th, res and (res["status"], res["time"], res["nodes"]), r["dng"], flush=True)
