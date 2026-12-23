"""前処理だけを回して (根の LP に入ったら止める)、PRELCG P の行の列挙の秒・手間・得を数える。先端 (../es_wtip、cbb9c817e1)・1T・種 1・印なし + 診断 PRBCMP_CAPDBG。
    python3 -I analysis/worse031_20261223/enum_run.py 問題の一覧 出力.jsonl [--par N] [--cap 秒] [--env K=V ...] [--trace 置き場]
- 対象の問題 = 一覧のファイル (1 行 1 問)。止めても続きから回る。--cap (既定 60 秒) を越えたら止めて "cut": true。
- 得と手間 (pwork) は 1T で決定的。秒は並行の揺れを含む目安。enumdbg の点は 1 回目の列挙の分だけ (行数, 手間, 得) で残す。"""
import json, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
W, V = ROOT.parent / "es_wtip", ROOT.parent / "es_v031"
sys.path.insert(0, str(ROOT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
a = sys.argv
def opt(k, d): return a[a.index(k) + 1] if k in a else d
OUT, PAR, CAP, TR = Path(a[2]), int(opt("--par", "1")), float(opt("--cap", "60")), opt("--trace", None)
EX = dict(x.split("=", 1) for x in a[a.index("--env") + 1].split("+")) if "--env" in a else {}
done = {json.loads(l)["p"] for l in OUT.read_text().splitlines()} if OUT.exists() else set()
lock = threading.Lock()


def one(p):
    if p in done: return
    try: mps = rb.fetch(p, ROOT / ".miplib_cache")
    except Exception as e:  # noqa: BLE001
        with lock, open(OUT, "a") as f: f.write(json.dumps({"p": p, "err": str(e)[:100]}) + "\n")
        return
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(PYTHONPATH=str(W / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_PRBCMP_CAPDBG="1", **EX)
    t0 = time.time()
    pr = subprocess.Popen([sys.executable, str(V / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "600", "--threads", "1"], cwd="/", env=env,
                          stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, errors="replace")
    cut = [False]
    def killer(): cut[0] = True; pr.kill()
    tm = threading.Timer(CAP, killer); tm.start()
    lines, end = [], "exit"
    for l in pr.stderr:
        lines.append(l)
        if "solving the root LP" in l or "SHRINK presolve end" in l: end = "rootlp"; pr.kill(); break
    tm.cancel(); pr.wait()
    if cut[0]: end = "cut"
    t = "".join(lines)
    pas = [(int(x), float(s), float(w), float(e)) for x, s, w, e in re.findall(r"PRELCG P pass (\d+): .*?\(([\d.]+)s, pwork ([\d.e+]+);.*?enumeration ([\d.]+)s", t)]
    pts = []
    for r, n, w, c, lg, g in re.findall(r"enumdbg rows (\d+) of (\d+) pw (\S+) cap (\S+) lg (\S+) gain (\d+)", t):
        if pts and int(r) < pts[-1][0]: break
        pts.append((int(r), float(w), int(g))); n0, c0 = int(n), float(c)
    if TR: Path(TR).mkdir(parents=True, exist_ok=True); (Path(TR) / f"{p}.txt").write_text(t)
    step = max(1, len(pts) // 60)
    r = {"p": p, "end": end, "secs": round(time.time() - t0, 1), "passes": pas[:12], "ext": "PRBEXT: the enumeration runs past" in t,
         "enum_rows": n0 if pts else None, "cap": c0 if pts else None, "pts": pts[::step] + pts[-1:]}
    with lock, open(OUT, "a") as f: f.write(json.dumps(r) + "\n")


with ThreadPoolExecutor(PAR) as ex: list(ex.map(one, [l.strip() for l in open(a[1]) if l.strip()]))
print("enum-done")
