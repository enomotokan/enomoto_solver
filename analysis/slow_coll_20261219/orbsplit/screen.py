"""試作 B+A (ENOMOTO_MIP_ORBGRP_LAZYK=1・ENOMOTO_MIP_ORBGRP_SPLIT=1) で完全オービトープが増える問題を選ぶ下調べ (2026-12-20、HEAD5 の依頼):
python analysis/slow_coll_20261219/orbsplit/screen.py [結果 (既定 screen.jsonl)]
- 対象: analysis/orbpp_20261121/scan.jsonl で生成元が 1 本以上あった問題 (collection) のうち非零 300 万以下 (symfix/screen.py と同じ選び方)。
- 各問題を既定 (def) と B+A (ba) で、対称性の検出の直後に止めて (診断 ENOMOTO_MIP_DEBUG_STOP_AFTER_SYM) 解き、
  ORBGRP のオービトープの数と行の数・完全オービトープの数・検出の秒を残す。1T、上限 120 秒 (止めるまで)。
- B+A で ORBGRP のオービトープ (の行) が増えた問題だけを、本番 (300 秒) で既定と B+A で比べる。
- 止めても同じコマンドで続きから回る。"""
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
            if r["problem"] not in probs:
                probs.append(r["problem"])
            break
done = set()
if OUT.exists():
    done = {(json.loads(l)["problem"], json.loads(l)["cfg"]) for l in OUT.read_text().splitlines() if l.strip()}
CFGS = {"def": {}, "ba": {"ENOMOTO_MIP_ORBGRP_LAZYK": "1", "ENOMOTO_MIP_ORBGRP_SPLIT": "1"}}
PAT = re.compile(r"MIP: symmetry: (ORBGRP: .*|\d+ full orbitopes.*|\d+ generators, \d+ orbits on \d+ columns.*|none.*)")
CACHE = Path(os.environ.get("MIPLIB_CACHE", str(WT / ".miplib_cache")))
for p in probs:
    for c, extra in CFGS.items():
        if (p, c) in done:
            continue
        try:
            mps = rb.fetch(p, CACHE)
        except Exception as e:  # noqa: BLE001
            open(OUT, "a").write(json.dumps({"problem": p, "cfg": c, "error": f"fetch: {e}"}) + "\n")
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
        sym = [m.group(1)[:200] for m in (PAT.search(l) for l in err.splitlines()) if m]
        orbgrp = [int(x) for x in re.findall(r"ORBGRP: (\d+) orbitopes \((\d+) rows\)", err) for x in x[:1]]
        orows = [int(y) for _, y in re.findall(r"ORBGRP: (\d+) orbitopes \((\d+) rows\)", err)]
        stopped = "stopped after the symmetry detection" in err
        rec = {"problem": p, "cfg": c, "orbgrp": orbgrp, "orbgrp_rows": orows, "sym": sym, "stopped": stopped, "secs": round(time.time() - t0, 1)}
        open(OUT, "a").write(json.dumps(rec) + "\n")
        print(p, c, stopped, orbgrp, orows, rec["secs"], flush=True)
