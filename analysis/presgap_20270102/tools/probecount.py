"""行の試し (ENOMOTO_MIP_ROWPROBE) の当たりを試作のログで数える: python3 probecount.py <拡張の置き場所> <MPS のフォルダ> <出力 jsonl> <並列> <秒> [環境変数=値 ...]
1T・種 1。ROWPROBE の集計の行が出たらその場で止める (求解はしない)。済みの問題は飛ばす。"""
import json, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
py, inst, out, J, TL = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4]), float(sys.argv[5]); R = Path(__file__).resolve().parents[3]
E = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=py, ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1") | dict(a.split("=", 1) for a in sys.argv[6:])
done = {json.loads(l)["p"] for l in open(out)} if out.exists() else set(); lock = threading.Lock()
PAT = re.compile(r"ROWPROBE: (\d+) candidates \((\d+) row sides\), (\d+) tried, (\d+) tightened .*?, (\d+) columns tightened, (\d+) exact ends, (\d+) columns fixed, (\d+) reached a leaf, (\d+) cores not confirmed, (\d+) conflicts; LP (\S+) -> (\S+?)( \(not kept\))?; ticks LP (\S+) probe (\S+) \((\S+)s, first (\S+?)s\)")
def f(m):
    p = m.name.split(".mps")[0]; t0 = time.time(); q = subprocess.Popen([sys.executable, str(R / "analysis/rel240g_20261228/worker.py"), "ours", str(m), str(TL), "1", "1e-4"], env=E, stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True, errors="replace")
    k = threading.Timer(TL + 60, q.kill); k.start(); r = dict(p=p, st="none"); cols = []
    for l in q.stderr:
        if "ROWPROBE column" in l: cols.append("i" if "(integer" in l else "c")
        if "ROWPROBE:" in l:
            g = PAT.search(l)
            r = dict(p=p, st="ok", **dict(zip("cand rows tried rhit chit exact fix leaf weak conf z0 z1".split(), [float(v) if i > 9 else int(v) for i, v in enumerate(g.groups()[:12])])), back=bool(g[13]), tlp=float(g[14]), tpr=float(g[15]), s=float(g[16]), first=float(g[17]), kinds="".join(sorted(set(cols)))) if g else dict(p=p, st="parse", line=l); break
        if re.search(r"MIP: root LP [0-9-]", l): r["st"] = "skip"; break
    q.kill(); q.stderr.close(); q.wait(); k.cancel(); r["wall"] = round(time.time() - t0, 1)
    with lock: open(out, "a").write(json.dumps(r) + "\n")
with ThreadPoolExecutor(J) as X: list(X.map(f, [m for m in sorted(inst.glob("*.mps.gz")) if m.name.split(".mps")[0] not in done]))
