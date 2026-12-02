"""LCG の配分 (HYBRID の `g`) の比べ: python cmp3.py [出力 (既定 res_cmp3.jsonl)] → 1 行 1 回。途中から再開できる (同じ (問題, 設定, スレッド) は飛ばす)。
問題 × 設定 × {1, 4 スレッド}、種 1、60 秒。当方の呼び方は analysis/cpsat_20261202/worker.py の ours と同じ (暫定解の履歴つき)。
設定は base (既定)、t (`HYBRID=t`: Thompson の配分だけ)、tg (`HYBRID=tg`: LCG の探索役を腕に)、etg (`HYBRID=etg`: 副の流れにも)。1 問の回は続けて回す (台の速さの揺れが比べに入らないように)。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "res_cmp3.jsonl"
PROBS = ["square47", "splice1k1", "comp07-2idx", "neos-3555904-turama", "bnatt400", "ex9",
         "30n20b8", "lectsched-5-obj", "ex10", "k1mushroom", "chromaticindex512-7", "mzzv42z"]
CONFS = {"base": "", "t": "ENOMOTO_MIP_HYBRID=t", "tg": "ENOMOTO_MIP_HYBRID=tg", "etg": "ENOMOTO_MIP_HYBRID=etg"}
TL = 60
done = set()
if OUT.exists():
    done = {(r["problem"], r["conf"], r["threads"]) for r in map(json.loads, OUT.read_text().splitlines())}
for p in PROBS:
    for th in (1, 4):
        for c, env in CONFS.items():
            if (p, c, th) in done:
                continue
            t0 = time.time()
            r = subprocess.run([sys.executable, str(WT / "analysis/cpsat_20261202/worker.py"), "ours", str(WT / ".miplib_cache" / f"{p}.mps"), str(TL), str(th), "1"],
                               cwd=WT, capture_output=True, text=True, env=dict(os.environ, CPSAT_OURS_ENV=env))
            try:
                res = json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1])
            except Exception:  # noqa: BLE001
                res = {"status": "crash", "returncode": r.returncode, "tail": r.stderr[-300:]}
            with open(OUT, "a") as f:
                f.write(json.dumps({"problem": p, "conf": c, "env": env, "threads": th, "tl": TL, "result": res, "wall": round(time.time() - t0, 1),
                                    "nproc": os.cpu_count(), "at": time.strftime("%H:%M:%S")}) + "\n")
            print(p, th, c, res.get("status"), res.get("objective"), res.get("bound"), res.get("nodes"), round(res.get("time") or 0, 1), flush=True)
