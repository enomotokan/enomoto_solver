"""SMALLCOEF の直しの決定性と道筋の変化: リポジトリの根から timeout 6900 python analysis/smallcoef_20261211/det.py
P58 × 1T × 種 1 × 60 秒を、直した版 (pc) で 2 回 (rep 1・2)、今の先端 (head) で 1 回解く。pc の 2 回の一致で決定性を、
head との比べで道筋が変わった問題を見る。版は PYTHONPATH の先頭に置く所 (スクラッチの inst-<版>) で切り替える。ENOMOTO_* は外し、
OPENBLAS_NUM_THREADS=1。済んだ行は飛ばす (同じ命令で続きから)。結果は res_det.jsonl (1 行 1 回)。"""
import json, os, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "analysis" / "cbcimpl_20261029"))
from probs import PROBS  # noqa: E402

S = "/tmp/claude-0/-home-user-enomoto-solver/bd5a46ac-8ff9-5b08-a008-d1cf7563b4a5/scratchpad"
VERS = sys.argv[1:] or ["pc"]
# 比べる先の版 (2 つ目の引数、既定は head)
BASE = VERS[1] if len(VERS) > 1 else "head"
TL = 60
ROWS = [(p, v, rep) for p in PROBS for v, rep in [(VERS[0], 1), (BASE, 1), (VERS[0], 2)]]


def main():
    # 結果のファイル: 既定は res_det.jsonl (SMALLCOEF の pc)。ほかの版は res_det_<版>.jsonl
    out = Path(__file__).parent / ("res_det.jsonl" if VERS[0] == "pc" else f"res_det_{VERS[0]}.jsonl")
    done = set()
    if out.exists():
        for l in open(out):
            r = json.loads(l)
            done.add((r["problem"], r["ver"], r["rep"]))
    for key in ROWS:
        if key in done:
            continue
        p, v, rep = key
        env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(PYTHONPATH=f"{S}/inst-{v}", ENOMOTO_T_MIP_SEED="1", OPENBLAS_NUM_THREADS="1")
        cmd = [sys.executable, str(ROOT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(ROOT / ".miplib_cache" / f"{p}.mps"),
               "--time-limit", str(TL), "--threads", "1"]
        t = time.time()
        try:
            pr = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=TL * 3 + 60)
            res = json.loads(pr.stdout.strip().splitlines()[-1]) if pr.stdout.strip() else {"status": "crash", "rc": pr.returncode, "err": pr.stderr[-300:]}
        except subprocess.TimeoutExpired:
            res = {"status": "killed"}
        row = {"problem": p, "ver": v, "rep": rep, "result": res, "wall": round(time.time() - t, 1)}
        with open(out, "a") as f:
            f.write(json.dumps(row) + "\n")
        print(p, v, rep, res.get("status"), res.get("nodes"), res.get("objective"), flush=True)


if __name__ == "__main__":
    main()
