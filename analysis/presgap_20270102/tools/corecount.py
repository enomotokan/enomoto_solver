"""`solve_under` の核のうち、理由の付かない伝播のせいで「仮定の全部」に戻したものを既定の設定で数える (ENOMOTO_MIP_DEBUG_CORE):
python3 corecount.py <拡張の置き場所> <MPS のフォルダ> <出力 jsonl> <並列> <秒> <スレッド> [環境変数=値 ...]。並列なので秒は目安"""
import json, os, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
py, inst, out, J, TL, T = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4]), sys.argv[5], sys.argv[6]; R = Path(__file__).resolve().parents[3]
E = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=py, ENOMOTO_MIP_DEBUG_CORE="1", ENOMOTO_T_MIP_SEED="1") | dict(a.split("=", 1) for a in sys.argv[7:])
done = {json.loads(l)["p"] for l in open(out)} if out.exists() else set(); lock = threading.Lock()
def f(m):
    p = m.name.split(".mps")[0]; n = a = 0; ex = []
    q = subprocess.Popen([sys.executable, str(R / "analysis/rel240g_20261228/worker.py"), "ours", str(m), TL, T, "1e-4"], env=E, stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True, errors="replace")
    k = threading.Timer(float(TL) * 2 + 60, q.kill); k.start()
    for l in q.stderr:
        if "DEBUG_CORE" in l:
            n += 1
            if "all true" in l:
                a += 1; ex += [l.strip()[:300]] * (len(ex) < 3)
    q.wait(); k.cancel()
    with lock: open(out, "a").write(json.dumps(dict(p=p, cores=n, all=a, ex=ex)) + "\n")
with ThreadPoolExecutor(J) as X: list(X.map(f, [m for m in sorted(inst.glob("*.mps.gz")) if m.name.split(".mps")[0] not in done]))
