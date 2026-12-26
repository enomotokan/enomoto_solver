"""プロービングの中で対称性の制約を伝播しているのは ORBPP_REPROBE だけなので、P58 と drayage 5 問で、それが働く問題と、
プロービングの中のオービトープの固定を外した形 (ENOMOTO_MIP_ORBPP_REPROBE=r) で変わる問題を数える。最初の対称性の検出の後で止める (木は解かない)。
python3 count.py → res.jsonl"""
import json, os, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[1]
sys.path.insert(0, str(W / "scripts")); import run_miplib_benchmark as rb
P = json.load(open(W / "analysis/lcggain_20261208/p58.json"))
P += [p for p in ("drayage-25-23", "drayage-100-23", "drayage-25-27", "drayage-25-32", "drayage-100-12") if p not in P]
out = open(D / "res.jsonl", "w")
for p in P:
    for a in ("0", "r"):
        e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": str(W / "python"), "ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_DEBUG_STOP_AFTER_SYM": "1"}
        if a == "r": e["ENOMOTO_MIP_ORBPP_REPROBE"] = "r"
        try: f = rb.fetch(p, W / ".miplib_cache")
        except Exception as x: print(p, "取れない", x); break
        t = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(f), "--time-limit", "200", "--threads", "1"], env=e, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace").stdout
        L = [re.sub(r" \([^()]*[\d.]+s[^()]*\)$", "", l[15:]) for l in t.splitlines() if l.startswith("MIP: symmetry:") and re.search(r"ORBPP|SST cuts|full orbitopes|orbital fixing with|PPLEX|packing orbitopes|: none", l)]
        r = {"p": p, "a": a, "stopped": "stopped after the symmetry" in t, "lines": L}
        out.write(json.dumps(r, ensure_ascii=False) + "\n"); out.flush()
        print(p, a, r["stopped"], *L, sep=" | ", flush=True)
