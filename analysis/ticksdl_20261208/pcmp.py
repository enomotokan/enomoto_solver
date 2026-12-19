"""P (MIPLIB 58 問、analysis/cbcimpl_20261029/probs.py) × 1・4 スレッド × 種 1 × 60 秒で、3 つの設定を比べる: python pcmp.py → res_p.jsonl に足す (途中から再開できる)。
- base: 直す前のビルド (/home/user/es_tdl_base、取り込み 1f716fcec)
- new: 直した既定 (/home/user/es_tdl_new。DLSTRICT の j・l、PREMARG の p)
- tf: new + `ENOMOTO_MIP_TICKFILL=csd` (数え漏れの直しのうち check_default が一致する 3 文字、既定オフ)
ビルドは PYTHONPATH でその作業木の python/ を先に置いて選ぶ (行の `so` に読み込んだ場所を書く)。同じ (問題, スレッド) の 3 設定は続けて解き、順は問題ごとに回す。
外から上限 + 300 秒で止める (止めたら status killed)。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts")); sys.path.insert(0, str(D.parent / "cbcimpl_20261029"))
import run_miplib_benchmark as rb  # noqa: E402
from probs import PROBS  # noqa: E402
TL = 60
CFGS = {"base": ("/home/user/es_tdl_base", {}), "new": ("/home/user/es_tdl_new", {}), "tf": ("/home/user/es_tdl_new", {"ENOMOTO_MIP_TICKFILL": "csd"})}
OUT = D / "res_p.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l); done.add((r["problem"], r["cfg"], r["threads"]))
names = list(CFGS)
for i, p in enumerate(PROBS):
    for th in (1, 4):
        order = names[(i + th) % 3:] + names[:(i + th) % 3]
        for c in order:
            if (p, c, th) in done:
                continue
            wt, ev = CFGS[c]
            mps = rb.fetch(p, WT / ".miplib_cache")
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update({"ENOMOTO_MIP_THREADS": str(th), "ENOMOTO_T_MIP_SEED": "1", "PYTHONPATH": f"{wt}/python", **ev})
            t0 = time.time()
            try:
                pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", str(th)],
                                    cwd=WT, env=env, capture_output=True, text=True, timeout=TL + 300)
                res = [l for l in pr.stdout.splitlines() if l.startswith("{")]
                result = json.loads(res[-1]) if res else {"status": "crash", "stderr": pr.stderr[-500:]}
            except subprocess.TimeoutExpired:
                result = {"status": "killed"}
            result.pop("trace", None)
            row = {"problem": p, "cfg": c, "threads": th, "seed": 1, "tl": TL, "wall": round(time.time() - t0, 1), "result": result, "so": wt}
            with open(OUT, "a") as f:
                f.write(json.dumps(row) + "\n")
            print(p, c, th, result.get("status"), result.get("time"), result.get("objective"), row["wall"], flush=True)
