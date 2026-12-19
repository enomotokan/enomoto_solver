"""当方の前処理の後の LP を、直した書き出しで測り直す (analysis/lpstrong_20261218 の段 2 の 3)。
使い方 (リポジトリの根から): PYTHONPATH=<highspy 1.16.1> python3 analysis/lpstrong_20261218/ours3.py [問題 ...]  (省略時は order.txt の全部)
  → res_ours3.jsonl に 1 問 1 行 (同じ問題は飛ばす)。
- d2: `ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2` (クリーク行の拡張・ROWCLEAN の後、対称性の行の前)。
- d3: `ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3` (対称性の行・SMS の行を足した後、solver を作る直前)。成分に分けた問題 (`split`) は書かれない。
12-19 の直しで `dump_mps` は目的の定数項を書き、成分分解の子は書き出しを上書きしない。`ENOMOTO_MIP_DEBUG_STOP_PRESOLVED` で d3 の後に止める。
値は書き出した問題の LP を HiGHS (前処理なし) で解いたもの。1 スレッド、各問 TL 秒 (既定 300)。"""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path
import highspy
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
TL = float(os.environ.get("TL", "300"))
OUT = D / "res_ours3.jsonl"


def lp(f):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("presolve", "off")
    h.setOptionValue("time_limit", TL); h.readModel(str(f))
    n = h.getNumCol()
    if n:
        h.changeColsIntegrality(n, list(range(n)), [highspy.HighsVarType.kContinuous] * n)
    h.run()
    return h.getInfo().objective_function_value, h.modelStatusToString(h.getModelStatus()), [h.getNumRow(), n]


def one(p):
    mps = rb.fetch(p, WT / ".miplib_cache")
    with tempfile.TemporaryDirectory() as td:
        d2, d3, log = Path(td) / "d2.mps", Path(td) / "d3.mps", Path(td) / "log"
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2=str(d2), ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3=str(d3), ENOMOTO_MIP_DEBUG_STOP_PRESOLVED="1",
                   ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_THREADS="1", OPENBLAS_NUM_THREADS="1")
        cmd = [sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "1"]
        t0 = time.time()
        with open(log, "w") as lf:
            pr = subprocess.Popen(cmd, cwd=WT, env=env, stdout=subprocess.DEVNULL, stderr=lf)
            seen = None
            while pr.poll() is None and time.time() - t0 < TL + 60:
                time.sleep(0.5)
                # 成分に分けたら d3 は来ない (d2 は分ける前に書き終わっている)。`COMPSPLIT:` の行の後 30 秒待って d3 が来なければ止める
                if seen is None and "COMPSPLIT:" in log.read_text(errors="replace"):
                    seen = time.time()
                if seen is not None and time.time() - seen > 30:
                    break
            if pr.poll() is None:
                pr.kill()
            pr.wait()
        split = not (d3.exists() and d3.stat().st_size > 0) and "COMPSPLIT:" in log.read_text(errors="replace")
        r = {"problem": p, "split": split, "s": round(time.time() - t0, 1)}
        for k, f in (("d2", d2), ("d3", d3)):
            if f.exists() and f.stat().st_size > 0:
                v, st, rc = lp(f)
                r.update({k: v, k + "_st": st, k + "_rc": rc})
    return r


def main(probs):
    probs = probs or (D / "order.txt").read_text().split()
    done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()
    for p in probs:
        if p in done:
            continue
        r = one(p)
        with open(OUT, "a") as f:
            f.write(json.dumps(r) + "\n")
        print(r, flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
