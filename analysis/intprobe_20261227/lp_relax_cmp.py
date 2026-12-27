"""MPS の整数の印を外した LP を、2 つの作業木で続けて直列に解き、答え・点の一致と秒を並べる。
python3 lp_relax_cmp.py 旧の作業木 新の作業木 出力.jsonl 問題 [問題 ...] (問題は .miplib_cache の名前。順は問題ごとに入れ替え、2 回ずつ)"""
import hashlib, json, os, subprocess, sys, tempfile, time
from pathlib import Path
CACHE = Path(__file__).resolve().parents[2] / ".miplib_cache"
if sys.argv[1] == "--one":
    from enomoto_solver import benchmark_highs as bh
    r = bh._read_our_model(Path(sys.argv[2])); t = time.perf_counter(); s = r[0].solve(); t = time.perf_counter() - t
    print("RES" + json.dumps({"t": round(t, 3), "obj": s["objective"], "status": s["status"], "x": hashlib.md5(repr(s["x"]).encode()).hexdigest(), "iter": s.get("lp_iterations")})); sys.exit()
old, new, out, ps = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env0.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_DEBUG_LPCHECK="1")
for i, p in enumerate(ps):
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / f"{p}.mps"; f.write_text("".join(l for l in open(CACHE / f"{p}.mps") if "'MARKER'" not in l))
        for tag in ("old", "new", "new", "old") if i % 2 == 0 else ("new", "old", "old", "new"):
            try:
                r = subprocess.run([sys.executable, "-W", "ignore", __file__, "--one", str(f)], env=dict(env0, PYTHONPATH=f"{old if tag == 'old' else new}/python"), capture_output=True, text=True, timeout=400)
                j = [json.loads(l[3:]) for l in r.stdout.splitlines() if l.startswith("RES")]; j = j[0] if j else {"status": "crash", "err": r.stderr[-300:]}; j["check"] = r.stderr.count("LPCHECK: doubtful")
            except subprocess.TimeoutExpired: j = {"status": "timeout"}
            open(out, "a").write(json.dumps({"p": p, "tag": tag, **j}, ensure_ascii=False) + "\n"); print(p, tag, j, flush=True)
