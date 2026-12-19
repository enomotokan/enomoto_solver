"""当方の前処理の後の LP の値を、クリーク行の拡張と ROWCLEAN の後の問題で測り直す (analysis/lpstrong_20261218 の段 1)。
measure.py の ours は `ENOMOTO_MIP_DEBUG_PRESOLVED_MPS` (src/mip/mod.rs の `report_outer_components`、前処理の直後) の問題で、
その後に既定で入るクリーク行の拡張 (`extend_clique_rows`)・ROWCLEAN を通っていない。ここでは `ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2`
(クリーク行の拡張と ROWCLEAN の後、SMS の行・対称性の行の前) で書き出した問題の LP を HiGHS で (前処理なし) 解く。
使い方 (リポジトリの根から): PYTHONPATH=<highspy 1.16.1> python3 analysis/lpstrong_20261218/ours2.py 問題 [...]
  → OUT (既定 res_ours2.jsonl) に 1 行ずつ (同じ問題は飛ばす)。問題は pre/<問題>.ours2.mps (コミットしない)。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(D))
sys.argv, _args = sys.argv[:1], sys.argv[1:]
import measure as ms  # noqa: E402  (measure は読み込むと引数の問題を測るので、引数を外してから読む)
OUT = D / os.environ.get("OUT", "res_ours2.jsonl")


def dump2(p, mps):
    f = ms.PRE / f"{p}.ours2.mps"
    t0 = time.time()
    if not f.exists():
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2=str(f) + ".part", ENOMOTO_MIP_THREADS="1", OPENBLAS_NUM_THREADS="1")
        cmd = [sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(ms.TL), "--threads", "1"]
        pr = subprocess.Popen(cmd, cwd=WT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        part = Path(str(f) + ".part")
        last = -1
        # dump_mps は名前を変えずに書くので、大きさが 3 秒変わらなくなるか、求解が終わるまで待つ
        while time.time() - t0 < ms.TL + 60:
            if part.exists():
                sz = part.stat().st_size
                if sz == last and sz > 0:
                    break
                last = sz
                time.sleep(3)
                continue
            if pr.poll() is not None:
                break
            time.sleep(0.5)
        if pr.poll() is None:
            pr.kill(); pr.wait()
        if part.exists() and part.stat().st_size > 0:
            part.rename(f)
    tpre = time.time() - t0
    return f if f.exists() else None, round(tpre, 1)


def main(probs):
    import highspy
    done = {json.loads(l)["problem"] for l in OUT.read_text().splitlines() if l.strip()} if OUT.exists() else set()
    for p in probs:
        if p in done:
            continue
        mps = ms.rb.fetch(p, WT / ".miplib_cache")
        g = highspy.Highs(); g.setOptionValue("output_flag", False); g.readModel(str(mps))
        sense_max = g.getLp().sense_ == highspy.ObjSense.kMaximize
        f, tpre = dump2(p, mps)
        row = {"problem": p, "ours2": None, "ours2_st": "no dump", "ours2_s": tpre}
        if f is not None:
            v, st = ms.hlp(f, sense_max)
            row.update(ours2=v, ours2_st=st)
        with open(OUT, "a") as fo:
            fo.write(json.dumps(row) + "\n")
        print(p, row["ours2"], row["ours2_st"], flush=True)


if __name__ == "__main__":
    main(_args)
