"""b2 の 3 個 (crow1・kfrac・kmax) で道筋が変わった P58 の問題の秒の比べ: python3 ab3.py → res_ab3.jsonl (続きから回る)
問題は res_path3.jsonl で 1 種でも「違う」もの。1T・4T × 種 1〜3、300 秒。1 本ずつ直列に、腕の順は組ごとに入れ替える。
1T で両腕とも時間切れと分かっている組は比が 1 と決まるので省く。集計は python3 ana2.py AB1 res_ab3.jsonl (4T は AB4)。"""
import json, os, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[2]; OUT = D / "res_ab3.jsonl"
sys.path.insert(0, str(W / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
Q = [json.loads(l) for l in open(D / "res_path3.jsonl")]; P = list(dict.fromkeys(r["p"] for r in Q if r["same"] is False))
TL = {(r["p"], r["s"]) for r in Q if r["def"]["status"] == r["b2"]["status"] == "time_limit"}
done = {(r["problem"], r["seed"], r["tag"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": str(W / "python")}
n = 0
for s in (1, 2, 3):
    for t in (1, 4):
        for p in P:
            if t == 1 and (p, s) in TL: continue
            n += 1
            for a in (("def", "b2"), ("b2", "def"))[n % 2]:
                tag = f"AB{t}_{a}"
                if (p, s, tag) in done: continue
                env = env0 | {"ENOMOTO_MIP_THREADS": str(t), "ENOMOTO_T_MIP_SEED": str(s)} | ({"ENOMOTO_MIP_NOCONST": "crow1,kfrac,kmax"} if a == "b2" else {})
                q = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(rb.fetch(p, W / ".miplib_cache")), "--time-limit", "300", "--threads", str(t)], env=env, capture_output=True, text=True, cwd="/")
                try: r = json.loads(q.stdout.strip().splitlines()[-1])
                except Exception: r = {"status": "crash", "nodes": 0, "time": 0, "objective": None, "bound": None, "err": q.stderr[-300:]}
                with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "seed": s, "tag": tag, "tl": 300, "result": {k: r.get(k) for k in ("status", "nodes", "time", "objective", "bound", "err")}}) + "\n")
                print(p, s, tag, r["status"], r["nodes"], round(r["time"], 1), flush=True)
print("ab3 全部終わり")
