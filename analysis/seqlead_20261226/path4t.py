"""4T で SAME+LEAD の道筋が既定と同じかを見る: python path4t.py 問題...。腕は既定 2 回 (4T 自体の揺れを見る) と sl。G5SEQ の行の数・根の LP・ノード・手間を出す"""
import json, os, re, subprocess, sys
W = os.path.dirname(os.path.abspath(__file__)); R = os.path.dirname(os.path.dirname(W))
for p in sys.argv[1:]:
    for arm in ("d", "sl", "d2"):
        e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(PYTHONPATH=f"{R}/python", OPENBLAS_NUM_THREADS="1", ENOMOTO_DEBUG_RACE="1")
        if arm == "sl": e.update(ENOMOTO_MIP_G5SEQ_LEAD="1", ENOMOTO_MIP_G5SEQ_SAME="1")
        q = subprocess.run([sys.executable, f"{R}/analysis/comp07_20261225/onerun.py", p, "4", "1", "600"], env=e, capture_output=True, text=True, errors="replace")
        j = json.loads(q.stdout.strip().splitlines()[-1]); g = q.stderr
        j.update(arm=arm, g5seq=g.count("G5SEQ scale"), roots=[int(a) for a in re.findall(r"MIP: root LP \S+ \((\d+) iters", g)][:3], ticks=re.findall(r"^MIP: TICKS cpu \S+ total (\d+)", g, re.M)[-1:])
        print(json.dumps(j), flush=True); open(f"{W}/path4t.jsonl", "a").write(json.dumps(j) + "\n")
