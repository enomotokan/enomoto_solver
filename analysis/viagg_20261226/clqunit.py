"""試作 ENOMOTO_MIP_CLQUNIT の前処理だけの比べ: python3 clqunit.py python の置き場 出力.jsonl 問題...
腕 (off・a・b・ab) ごとに前処理の後の行と根の LP の値・反復、書き出した問題を HiGHS (双対単体法・前処理なし・1T) で解いた反復と秒。1T・種 1"""
import json, os, re, subprocess, sys, tempfile, time
from pathlib import Path
R = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(R / "scripts"))
import run_miplib_benchmark as rb
def lp(f):
    import highspy
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(f)
    m, z = h.getNumRow(), h.getNumNz()
    for k, v in (("solve_relaxation", True), ("presolve", "off"), ("solver", "simplex"), ("threads", 1), ("time_limit", 600.0)):
        h.setOptionValue(k, v)
    t = time.time(); h.run(); i = h.getInfo()
    return {"m": m, "nz": z, "hlp": i.objective_function_value, "hit": i.simplex_iteration_count, "hs": round(time.time() - t, 2)}
if __name__ == "__main__":
    if sys.argv[1] == "--lp":
        print("C " + json.dumps(lp(sys.argv[2]))); sys.exit()
    for p in sys.argv[3:]:
        for a in ("off", "a", "b", "ab"):
            r = {"p": p, "arm": a}
            with tempfile.TemporaryDirectory() as d:
                f = d + "/a.mps"
                env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
                env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=sys.argv[1], ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_DIAG_VIAGG="start", ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2=f)
                if a != "off":
                    env["ENOMOTO_MIP_CLQUNIT"] = a
                q = subprocess.run([sys.executable, str(R / "analysis/viagg_20261226/one.py"), str(rb.fetch(p, R / ".miplib_cache")), "600"], env=env, cwd=R, capture_output=True, text=True)
                log = q.stdout + q.stderr
                r["log"] = [l[:260] for l in log.splitlines() if re.search(r"CLQUNIT|clique extension: \d|root LP size|root LP[: ]", l)][-14:]
                v = [json.loads(l[6:]) for l in log.splitlines() if l.startswith("VIAGG {")]
                r["obj"] = v[0]["obj"] if v else None
                if os.path.exists(f):
                    c = subprocess.run([sys.executable, __file__, "--lp", f], capture_output=True, text=True).stdout
                    r.update(json.loads(c[c.index("C {") + 2:]) if "C {" in c else {})
                    c = subprocess.run([sys.executable, str(R / "analysis/viagg_20261226/scaled.py"), "--file", f], capture_output=True, text=True).stdout
                    r["sc"] = json.loads(c[c.index("C {") + 2:]) if "C {" in c else None
            with open(sys.argv[2], "a") as g:
                g.write(json.dumps(r, ensure_ascii=False) + "\n")
            print(p, a, {k: r.get(k) for k in ("m", "nz", "obj", "hlp", "hit", "hs")}, (r.get("sc") or {}).get("scaled"), flush=True)
