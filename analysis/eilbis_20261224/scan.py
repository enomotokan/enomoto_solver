# 同じ型 (CLQTAB・CLQEXT_ROWS の既定化で根のカットの輪の上界が変わる問題) を数える。先端 ../es_tip7 (d9a35ed7f6) で、
# 既定と CLQTAB=0 + CLQEXT_ROWS=0 の 2 腕を、種 1・1T・時間上限 40 秒で根だけ見る (根の LP・最初のカットの輪の終わりの上界・選び方・辺の数)。
# 使い方: python3 analysis/eilbis_20261224/scan.py  (res_scan.jsonl に足す、続きから)
import json, os, re, subprocess, sys, gzip
from pathlib import Path
D = Path(__file__).resolve().parent; ROOT = D.parents[1]; W = ROOT.parent / "es_tip7"
OUT = D / os.environ.get("SCAN_OUT", "res_scan.jsonl"); LOGS = D / "logs_scan"; LOGS.mkdir(exist_ok=True)
P58 = "10teams 30n20b8 air03 assign1-5-8 beavma binkar10_1 blend2 blp-ar98 bppc4-08 cvs16r128-89 dcmulti drayage-100-23 drayage-25-23 eil33-2 exp-1-500-5-5 fiber flugpl gen-ip002 gen-ip054 gr4x6 graph20-20-1rand gt2 h80x6320d hypothyroid-k1 khb05250 markshare_4_0 mas74 mas76 mc11 mik-250-20-75-4 misc07 mzzv42z neos-1456979 neos-3083819-nubu neos-827175 neos-860300 neos-911970 neos-960392 neos17 neos5 neos8 noswot ns1116954 nu25-pr12 nw04 p0201 p200x1188c physiciansched6-2 pk1 qiu qnet1 ran14x18-disj-8 roll3000 rout sp150x300d supportcase26 swath1 timtab1".split()
PROBS = P58 + ["air04", "air05"]
ARMS = {"def": {}, "off2": {"ENOMOTO_MIP_CLQTAB": "0", "ENOMOTO_MIP_CLQEXT_ROWS": "0"}}
# SCAN_ARMS (JSON の腕の表)・SCAN_PROBS (空白区切り)・SCAN_OUT で差し替えられる (HFAM の根の数え)
ARMS = json.loads(os.environ["SCAN_ARMS"]) if "SCAN_ARMS" in os.environ else ARMS
PROBS = os.environ["SCAN_PROBS"].split() if "SCAN_PROBS" in os.environ else PROBS
done = {(r["problem"], r["arm"]) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()
sys.path.insert(0, str(ROOT / "scripts")); import run_miplib_benchmark as rb
for p in PROBS:
    mps = rb.fetch(p, ROOT / ".miplib_cache")
    for arm, x in ARMS.items():
        if (p, arm) in done: continue
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(W / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", **x)
        try:
            pr = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "40", "--threads", "1"], env=env, capture_output=True, text=True, cwd="/", timeout=300)
            log, out = pr.stderr, pr.stdout
        except subprocess.TimeoutExpired as e:
            log, out = (e.stderr or b"").decode() if isinstance(e.stderr, bytes) else (e.stderr or ""), ""
        with gzip.open(LOGS / f"{p}_{arm}.log.gz", "wt") as f: f.write(log)
        g = lambda rx, cast=float: (lambda m: cast(m.group(1)) if m else None)(re.search(rx, log))
        res = None
        for l in reversed(out.strip().splitlines()):
            if l.startswith("{"): res = json.loads(l); break
        e = [int(v) for v in re.findall(r"CUTMIX clique edges total (\d+) rows", log)]
        row = {"problem": p, "arm": arm, "root_lp": g(r"MIP: root LP ([0-9.e+-]+) \("), "cutloop": g(r"cut loop done: .*obj [0-9.e+-]+ -> ([0-9.e+-]+)"),
               "probe": g(r"cut selection probe \(\d+ rounds\): .*-> (\w+)", str), "edges_max": max(e) if e else None,
               "clqext_nnz": g(r"clique extension: \d+ rows extended, (\d+) nonzeros", int),
               "status": res and res.get("status"), "time": res and res.get("time"), "objective": res and res.get("objective"), "bound": res and res.get("bound"), "root_bound": res and res.get("root_bound"),
               "probe_line": g(r"cut selection probe \(\d+ rounds\): (.*)", str)}
        print(json.dumps(row), flush=True)
        with open(OUT, "a") as f: f.write(json.dumps(row) + "\n")
