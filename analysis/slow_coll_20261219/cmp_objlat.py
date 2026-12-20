"""OBJRAT の拡げ方の調べ (README 5.5 節、HEAD5 の依頼・利用者の問い): 前処理の前の元の問題で作る刻み (a) と、前処理の後に解く側が
作る刻み (b) を比べる。
- (a): count_objrat.py の analyze (solver.rs の ObjLat::of_exact・of_rational の Python の写し、整数列だけ) を元の問題に当てた粗い方。
- (b): 先端の既定 (OBJRAT は 2815a815a から既定) の診断 ENOMOTO_MIP_OBJLAT_DIAG の 1 行 (前処理の後の `lat_s` = ObjLat、`step` = 刻み)。
  出したら止まる。前処理の後の問題が空 (前処理で解けた) なら行は出ない。
使い方: python cmp_objlat.py 出力.jsonl 問題名... (取ったファイルは消す。.miplib_cache にあればそれを使う。出力にある問題は飛ばす)"""
import json, os, subprocess, sys, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent
WT = HERE.parents[1]
sys.path.insert(0, str(WT / "scripts")); sys.path.insert(0, str(HERE))
import run_miplib_benchmark as rb  # noqa: E402
import count_objrat as co  # noqa: E402
import highspy  # noqa: E402


def coarser(x, y):
    """刻み x が y より粗い (y がない、または x > y)"""
    return x is not None and (y is None or x > y * (1 + 1e-9))


def main():
    out = Path(sys.argv[1]); names = sys.argv[2:]
    done = {json.loads(l)["problem"] for l in out.read_text().splitlines() if l.strip()} if out.exists() else set()
    tmp = Path(tempfile.mkdtemp(prefix="cmplat_", dir=os.environ.get("TMPDIR_OBJRAT")))
    for p in names:
        if p in done:
            continue
        cached = WT / ".miplib_cache" / f"{p}.mps"
        row = {"problem": p}
        try:
            mps = cached if cached.exists() else rb.fetch(p, tmp)
            h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(mps)); lp = h.getLp()
            isint = [int(t) != 0 for t in lp.integrality_] if len(lp.integrality_) else [False] * lp.num_col_
            ex, rs, w, reason = co.analyze(list(lp.col_cost_), list(lp.col_lower_), list(lp.col_upper_), isint, lp.offset_)
            del h, lp
            a = rs if (rs is not None and not reason and coarser(rs, ex)) else ex
            row.update({"a_exact": ex, "a_rat": rs, "a_rat_reason": reason, "a": a})
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update({"ENOMOTO_MIP_THREADS": "1", "ENOMOTO_MIP_OBJLAT_DIAG": "1", "OPENBLAS_NUM_THREADS": "1"})
            try:
                r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "600", "--threads", "1"],
                                   env=env, capture_output=True, text=True, timeout=900)
                lines = [l for l in r.stderr.splitlines() if l.startswith("OBJLAT_DIAG ")]
                if lines:
                    d = json.loads(lines[0][len("OBJLAT_DIAG "):])
                    row.update({"b_lat": d.get("lat_s"), "b_step": d.get("step"), "b_hnf": d.get("hnf_s")})
                else:
                    row["b_none"] = "no OBJLAT_DIAG line (solved by the presolve or failed)"
            except subprocess.TimeoutExpired:
                row["b_none"] = "timeout"
            b = row.get("b_lat")
            row["a_coarser"] = coarser(a, b)
            row["a_only"] = a is not None and b is None and "b_none" not in row
        except Exception as err:  # noqa: BLE001
            row["error"] = str(err)[:200]
        finally:
            if not cached.exists():
                for f in tmp.glob(f"{p}.mps*"):
                    f.unlink()
        with open(out, "a") as f:
            f.write(json.dumps(row) + "\n")
        print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
