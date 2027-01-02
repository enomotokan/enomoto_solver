"""一括当て: formsrc の all を切・入で、ノード上限 1・1T の根の終わりの下界を比べる (下界だけ。並列可)。python3 root_all.py MPS の置き場 秒 文字 問題 → root_all.jsonl"""
import json, os, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[1]; M, TL, V, p = sys.argv[1:5]
base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(W / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_NODE_LIMIT="1", ENOMOTO_T_MIP_SEED="1")
q = subprocess.run([sys.executable, str(W / "analysis/rel240g_20261228/worker.py"), "ours", f"{M}/{p}.mps.gz", TL, "1", "1e-4"], env=base | ({} if V == "0" else dict(ENOMOTO_MIP_FORMUP=V)), capture_output=True, text=True, errors="replace", cwd="/")
r = next((json.loads(l) for l in reversed(q.stdout.splitlines()) if l.startswith("{")), dict(status="crash", err=q.stderr[-300:]))
open(D / "root_all.jsonl", "a").write(json.dumps(dict(p=p, v=V, tl=TL, log=[l for l in q.stderr.splitlines() if "FORMUP" in l][:6], result=r), ensure_ascii=False) + "\n")
