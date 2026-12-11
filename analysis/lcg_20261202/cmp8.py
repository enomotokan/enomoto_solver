"""LCG の配分 (HYBRID の `g`) の比べ: python cmp8.py [出力 (既定 res_cmp8.jsonl)] → 1 行 1 回。途中から再開できる (同じ (問題, 設定, スレッド) は飛ばす)。
問題 × 設定 × {1, 4 スレッド} × 種 {1, 2, 3}、60 秒。当方の呼び方は analysis/cpsat_20261202/worker.py の ours と同じ (暫定解の履歴つき)。
設定は tgs・tgse (12・13 節: ギャップの事前 s に、節の最小化 e を重ねる)。種 1〜3 (lectsched・30n20b8 の損が揺れかを見る)。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "res_cmp8.jsonl"
PROBS = ["square47", "splice1k1", "comp07-2idx", "neos-3555904-turama", "bnatt400", "ex9",
         "30n20b8", "lectsched-5-obj", "ex10", "k1mushroom", "chromaticindex512-7", "mzzv42z"]
CONFS = {"tgs": "ENOMOTO_MIP_HYBRID=tg ENOMOTO_MIP_LCGGAP=s", "tgse": "ENOMOTO_MIP_HYBRID=tg ENOMOTO_MIP_LCGGAP=s ENOMOTO_MIP_LCGX=e"}
TL = 60
done = set()
if OUT.exists():
    done = {(r["problem"], r["conf"], r["threads"], r.get("seed", 1)) for r in map(json.loads, OUT.read_text().splitlines())}
for p in PROBS:
  for seed in (1, 2, 3):
    for th in (1, 4):
        for c, env in CONFS.items():
            if (p, c, th, seed) in done:
                continue
            t0 = time.time()
            r = subprocess.run([sys.executable, str(WT / "analysis/cpsat_20261202/worker.py"), "ours", str(WT / ".miplib_cache" / f"{p}.mps"), str(TL), str(th), str(seed)],
                               cwd=WT, capture_output=True, text=True, env=dict(os.environ, CPSAT_OURS_ENV=env))
            try:
                res = json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1])
            except Exception:  # noqa: BLE001
                res = {"status": "crash", "returncode": r.returncode, "tail": r.stderr[-300:]}
            with open(OUT, "a") as f:
                f.write(json.dumps({"problem": p, "conf": c, "env": env, "threads": th, "seed": seed, "tl": TL, "result": res, "wall": round(time.time() - t0, 1),
                                    "nproc": os.cpu_count(), "at": time.strftime("%H:%M:%S")}) + "\n")
            print(p, seed, th, c, res.get("status"), res.get("objective"), res.get("bound"), res.get("nodes"), round(res.get("time") or 0, 1), flush=True)
