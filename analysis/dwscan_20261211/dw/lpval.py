"""確かめ・比べ用: 前処理の後の問題 (dump.py の書き出し) と元の問題の LP 緩和の値を highspy で出す。lpval.jsonl に追記。"""
import gzip, json, shutil, sys, tempfile, time
from pathlib import Path
import highspy
HERE = Path(__file__).resolve().parent
WT = HERE.parents[2]
out = HERE / "lpval.jsonl"
done = {json.loads(l)["problem"] for l in open(out)} if out.exists() else set()


def lp(path):
    h = highspy.Highs()
    h.setOptionValue("output_flag", False)
    h.setOptionValue("threads", 1)
    h.readModel(str(path))
    h.setOptionValue("solve_relaxation", True)
    t = time.time()
    h.run()
    return h.getInfo().objective_function_value, h.modelStatusToString(h.getModelStatus()), round(time.time() - t, 1)


for p in sys.argv[1:]:
    if p in done:
        continue
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / f"{p}.mps"
        with gzip.open(f"/home/user/dwscan_pre/{p}.mps.gz", "rb") as a, open(f, "wb") as b:
            shutil.copyfileobj(a, b)
        pre = lp(f)
    orig = lp(WT / ".miplib_cache" / f"{p}.mps")
    r = dict(problem=p, lp_pre=pre[0], lp_pre_status=pre[1], lp_orig=orig[0], lp_orig_status=orig[1], secs=[pre[2], orig[2]])
    with open(out, "a") as fo:
        fo.write(json.dumps(r) + "\n")
    print(r, flush=True)
