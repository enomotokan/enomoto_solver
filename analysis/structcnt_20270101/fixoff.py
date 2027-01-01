"""dump.py の取りこぼし (書き出しの直後に終わるので、標準エラーの最後の行が失われることがある) の目的の定数を、読めるまで走らせ直して埋める: python3 fixoff.py <置く所>"""
import gzip, json, os, re, shutil, subprocess, sys
from pathlib import Path
S = Path(sys.argv[1]); W = Path(__file__).resolve().parents[2]; R = [json.loads(l) for l in open(S / "pre.jsonl")]; O = open(S / "pre2.jsonl", "a"); D = {json.loads(l)["problem"] for l in open(S / "pre2.jsonl")}
for r in R:
    p = r["problem"]
    if p in D: continue
    if r["src"] == "ours" and (r["offset"] is None or not re.search(r"offset [-\d.e+]+\)", r["log"])):
        f = S / "w" / f"{p}.fx.mps"; f.write_bytes(gzip.open(S / "mps" / f"{p}.mps.gz").read()); d = S / "w" / f"{p}.fx.pre.mps"
        e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3=str(d), ENOMOTO_MIP_DEBUG_STOP_PRESOLVED="1", ENOMOTO_MIP_THREADS="1", PYTHONPATH=str(W / "python"), OPENBLAS_NUM_THREADS="1")
        for _ in range(60):
            q = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(f), "--time-limit", "900", "--threads", "1"], cwd=W, env=e, capture_output=True, text=True); m = re.search(r"before the dump, offset ([-\d.e+]+)\)", q.stderr)
            if m and d.read_bytes() == (S / "pre" / f"{p}.mps").read_bytes(): r["offset"] = float(m.group(1)); r["log"] = m.group(0); break
        f.unlink(); d.unlink()
    O.write(json.dumps(r, ensure_ascii=False) + "\n"); O.flush()
