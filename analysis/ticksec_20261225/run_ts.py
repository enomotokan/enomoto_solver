"""段ごとの 秒 ÷ tick (HEAD5 の依頼、2026-12-25)。診断 ENOMOTO_MIP_TKSCAN=2 と perf の標本 (cpu-clock) を同時に取る。
python3 run_ts.py 作業木 問題の一覧.json 秒 出力.jsonl 並列数 perf の場所 [NAME=VALUE ...]
CPU 秒の比を見るだけなので並べて回す (秒の比べには使わない)。続きから回る。標本は関数ごとの CPU 秒の見積もり (割合 × 全体) にして残す。"""
import json, os, re, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
M = Path(__file__).resolve().parents[2]
wt, probs, tl, out, par, perf = Path(sys.argv[1]), json.load(open(sys.argv[2])), sys.argv[3], Path(sys.argv[4]), int(sys.argv[5]), sys.argv[6]
ex = dict(a.split("=", 1) for a in sys.argv[7:])
sys.path.insert(0, str(wt / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
done = {json.loads(l)["problem"] for l in open(out)} if out.exists() else set()
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_TKSCAN="2", ENOMOTO_DEBUG_TICKSUM="1", PYTHONPATH=str(wt / "python"), **ex)
HZ = 199


def short(s):
    """Rust の飾り名 (v0) から、末尾の名前を 3 つまで取り出す"""
    s = s.split(".llvm.")[0]
    if not s.startswith("_R"):
        return s[:60]
    t = []
    for m in re.finditer(r"(?<![0-9])(\d{1,2})_?(?=[A-Za-z_])", s):
        n = int(m.group(1)); a = s[m.end():m.end() + n]
        if len(a) == n and re.fullmatch(r"\w+", a) and n > 1:
            t.append(a)
    t = [x for x in t if len(x) > 2 and not x.startswith("_") and "Nt" not in x]
    return "::".join(t[-2:])


def one(p):
    mps = rb.fetch(p, M / ".miplib_cache"); t0 = time.time()
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPD", "/tmp")) as td:
        pr = subprocess.run([perf, "record", "-q", "-e", "cpu-clock", "-F", str(HZ), "-o", f"{td}/p", "--", sys.executable, str(wt / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", tl, "--threads", "1"], env=env, capture_output=True, text=True, cwd="/")
        rep = subprocess.run([perf, "report", "-i", f"{td}/p", "--stdio", "-g", "none", "--no-children", "-n", "-F", "sample,sym", "--sort", "sym"], capture_output=True, text=True).stdout
    fn = {}
    for l in rep.splitlines():
        m = re.match(r"\s+(\d+)\s+\[[.k]\]\s+(\S+)", l)
        if m:
            k = short(m.group(2)); fn[k] = fn.get(k, 0) + int(m.group(1)) / HZ
    tk = next((json.loads(l[7:]) for l in pr.stderr.splitlines() if l.startswith("TKSCAN {")), None)
    res = next((json.loads(l) for l in reversed(pr.stdout.splitlines()) if l.startswith("{")), {"status": "crash", "rc": pr.returncode, "err": pr.stderr[-500:]})
    lg = [l for l in pr.stderr.splitlines() if l.startswith(("TICKSUM", "MIP: root LP work", "MIP: root LP size"))]
    with open(out, "a") as f:
        f.write(json.dumps({"problem": p, "tl": float(tl), "env": ex, "result": res, "tk": tk, "log": lg, "fn": {k: round(v, 2) for k, v in sorted(fn.items(), key=lambda e: -e[1]) if v >= 0.05}, "wall": round(time.time() - t0, 1)}, ensure_ascii=False) + "\n")
    print(p, res.get("status"), round(time.time() - t0, 1), "tk" if tk else "NO-TK", len(fn), flush=True)


with ThreadPoolExecutor(par) as e:
    list(e.map(one, [p for p in probs if p not in done]))
