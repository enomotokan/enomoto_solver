"""TREEFAST の同じ道筋の確かめ: python same.py 秒 スレッド 問題 ... → 標準出力。
問題ごとに 既定 (TREEFAST=pcrbz)・確かめの口 (TREEFAST_CHECK=1)・前の形 (TREEFAST=0) を続けて解き、状態・ノード数・目的値と食い違いの数を並べる。
1 スレッドは決定的なので、ノード数と目的値が 3 つともそろえば同じ道筋。"""
import json, os, subprocess, sys
from pathlib import Path
WT = Path(__file__).resolve().parents[2]
tl, th, names = float(sys.argv[1]), int(sys.argv[2]), sys.argv[3:]
code = """
import sys, json
sys.path.insert(0, %r)
import run_miplib_benchmark as rb
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
m, _, _, _ = rb._read_our_model_compat(bh, Path(sys.argv[1]))
r = dict(m.solve(None, False, float(sys.argv[2]), None, None, int(sys.argv[3])))
print("RESULT " + json.dumps({k: r.get(k) for k in ("status", "objective", "nodes")}))
""" % str(WT / "scripts")
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb
base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
for n in names:
    mps = rb.fetch(n, WT / ".miplib_cache")
    row = []
    for lab, extra in (("既定", {}), ("確かめ", {"ENOMOTO_MIP_TREEFAST_CHECK": "1"}), ("前", {"ENOMOTO_MIP_TREEFAST": "0"})):
        p = subprocess.run([sys.executable, "-c", code, str(mps), str(tl), str(th)], env=base | extra, capture_output=True, text=True, timeout=tl + 600)
        r = next((json.loads(l[7:]) for l in p.stdout.splitlines() if l.startswith("RESULT ")), {})
        mm = next((l.split()[1] for l in p.stderr.splitlines() if l.startswith("TREEFAST_CHECK:")), "-")
        row.append((lab, r.get("status"), r.get("nodes"), r.get("objective"), mm))
    same = len({(s, nd, None if o is None else round(o, 9)) for _, s, nd, o, _ in row}) == 1
    print(n, " | ".join(f"{lab} {s} {nd} {o} 食違い {mm}" for lab, s, nd, o, mm in row), "| 同じ" if same else "| 違う", flush=True)
