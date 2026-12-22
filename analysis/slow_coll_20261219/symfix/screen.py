"""neos-1324574 の直し (A: ENOMOTO_MIP_DEPDROP=sa、B: ENOMOTO_MIP_SYM_OF_ORBIT_AUTO) が効きうる問題を選ぶ下調べ:
python analysis/slow_coll_20261219/symfix/screen.py [結果 (既定 screen.jsonl)] [p58]
- 対象: analysis/orbpp_20261121/scan.jsonl で生成元が 1 本以上あった問題 (collection 248 問) のうち非零 300 万以下。
- 各問題を既定 (def) と A (DEPDROP=sa) で、対称性の検出の直後に止めて (診断 ENOMOTO_MIP_DEBUG_STOP_AFTER_SYM) 解き、
  DEPDROP が落とした等式の数と、対称性の行 (生成元・軌道・列) を残す。1T、上限 120 秒 (止めるまで)。
- B が効きうるのは軌道が 256 を超えうるとき (軌道の上の列 - 2 × (軌道 - 1) > 256)。A が効きうるのは DEPDROP が等式を落としたとき。
- 2 つ目の引数に p58 を渡すと、対象を P58 (analysis/lcggain_20261208/p58.json) にする (P58 の差が A+B によるものかを見る用、screen_p58.jsonl)。
- 止めても同じコマンドで続きから回る。問題のファイルは scripts/run_miplib_benchmark.py の fetch で取る。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "screen.jsonl"
rows = [json.loads(l) for l in open(WT / "analysis/orbpp_20261121/scan.jsonl")]
probs = []
for r in rows:
    for l in r["lines"]:
        m = re.search(r"symmetry: (\d+) generators, (\d+) orbits on (\d+) columns", l)
        if m and int(m.group(1)) > 0 and (r.get("nnz") or 0) <= 3_000_000:
            probs.append(r["problem"])
            break
if len(sys.argv) > 2 and sys.argv[2] == "p58":
    probs = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
done = set()
if OUT.exists():
    done = {(json.loads(l)["problem"], json.loads(l)["cfg"]) for l in OUT.read_text().splitlines() if l.strip()}
CFGS = {"def": {}, "A": {"ENOMOTO_MIP_DEPDROP": "sa"}}
SYM = re.compile(r"MIP: symmetry: (\d+) generators, (\d+) orbits on (\d+) columns|MIP: symmetry: none")
for p in probs:
    for c, extra in CFGS.items():
        if (p, c) in done:
            continue
        try:
            mps = rb.fetch(p, WT / ".miplib_cache")
        except Exception as e:  # noqa: BLE001
            rec = {"problem": p, "cfg": c, "error": f"fetch: {e}"}
            open(OUT, "a").write(json.dumps(rec) + "\n")
            continue
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update({"PYTHONPATH": str(WT / "python"), "OPENBLAS_NUM_THREADS": "1", "ENOMOTO_MIP_THREADS": "1", "ENOMOTO_MIP_LOG": "1",
                    "ENOMOTO_MIP_DEBUG_STOP_AFTER_SYM": "1", **extra})
        t0 = time.time()
        try:
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "120", "--threads", "1"],
                                env=env, capture_output=True, text=True, cwd="/", timeout=400)
            err = pr.stderr
        except subprocess.TimeoutExpired as e:
            err = (e.stderr or b"").decode(errors="replace") if isinstance(e.stderr, bytes) else (e.stderr or "")
        sym = [l.strip()[:300] for l in err.splitlines() if SYM.search(l)]
        dd = [l.strip()[:200] for l in err.splitlines() if "DEPDROP s:" in l]
        stopped = "stopped after the symmetry detection" in err
        rec = {"problem": p, "cfg": c, "sym": sym, "depdrop": dd, "stopped": stopped, "secs": round(time.time() - t0, 1)}
        open(OUT, "a").write(json.dumps(rec) + "\n")
        print(p, c, stopped, sym[:1], dd[:1], flush=True)
