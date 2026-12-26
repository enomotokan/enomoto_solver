"""切・入・ecn で前処理が違う問題を数える (求解はしない、秒は比べない): python3 precount.py <作業木> <出力.jsonl> <スレッド数> <種> [並列] [問題,...]
`ENOMOTO_DEBUG_PAIRDUMP` で、最初のプロービングの直後の組・行・列を書き出し、3 腕で中身 (hash) と組の数を比べる。
ログの PAIRROW・PRELCG の行 (秒は消す) も、根の LP の行までを比べる。根の LP に着いたら止める。"""
import hashlib, json, os, re, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[2]
WT = Path(sys.argv[1]).resolve(); OUT = Path(sys.argv[2]); TH, SEED = int(sys.argv[3]), int(sys.argv[4]); PAR = int(sys.argv[5]) if len(sys.argv) > 5 else 1
PR = sys.argv[6].split(",") if len(sys.argv) > 6 else (D.parent / "ecn23/problems.txt").read_text().split()
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
def one(j):
    p, arm = j; T = Path(tempfile.mkdtemp()); du, lg = T / "d", T / "l"
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(PYTHONPATH=str(WT / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=str(SEED), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_THREADS=str(TH), ENOMOTO_MIP_PAIRROW={"in": "1", "ecn": "ecn", "off": "0"}[arm], ENOMOTO_DEBUG_PAIRDUMP=str(du), ENOMOTO_MIP_DYNCOUNT="1")
    t0 = time.time(); why = "時間切れ"
    with open(lg, "w") as f:
        q = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(rb.fetch(p, MAIN / ".miplib_cache")), "--time-limit", "300", "--threads", str(TH)], cwd="/", env=env, stdout=subprocess.DEVNULL, stderr=f)
        while time.time() - t0 < 300:
            if q.poll() is not None: why = "終わり"; break
            s = lg.read_text(errors="replace"); i = s.find("PRELCG P: probing by")
            if du.exists() and i >= 0 and s.find("MIP: solving the root LP", i) >= 0: why = "根の LP"; break
            time.sleep(0.3)
        if q.poll() is None: q.kill(); q.wait()
    s = lg.read_text(errors="replace"); i = s.find("PRELCG P: probing by"); e = s.find("MIP: solving the root LP", max(i, 0)); s = s[:e] if e >= 0 else s
    L = [re.sub(r"\d[\d.e+-]*s\b|ticks \S+|pwork \S+", "_", l) for l in s.splitlines() if re.match(r"MIP: (PAIRROW|PRELCG P)|DYNCOUNT", l)]
    b = du.read_bytes() if du.exists() else None
    r = dict(p=p, arm=arm, threads=TH, seed=SEED, why=why, wall=round(time.time() - t0, 1), dump=b and hashlib.md5(b).hexdigest(), edges=b and b.count(b"\nE ") + b.startswith(b"E "), rows=b and b.count(b"\nR "), log=L)
    for x in (du, lg): x.unlink(missing_ok=True)
    T.rmdir(); return r
for p in PR: rb.fetch(p, MAIN / ".miplib_cache")  # 並べて取り寄せると競合する
R = {}
with ThreadPoolExecutor(PAR) as ex, open(OUT, "a") as o:
    for r in ex.map(one, [(p, a) for p in PR for a in ("off", "in", "ecn")]): R[r["p"], r["arm"]] = r; o.write(json.dumps(r, ensure_ascii=False) + "\n"); o.flush()
for p in PR:
    o, a, b = (R[p, k] for k in ("off", "in", "ecn")); c = lambda x, y: "なし" if not (x["dump"] and y["dump"]) else "同じ" if x["dump"] == y["dump"] else "違う"
    lg = lambda x: [l for l in x["log"] if "PAIRROW" not in l]
    print(f"{p:22s} {TH}T 組 {o['edges']} / {a['edges']} / {b['edges']} 行 {o['rows']} / {a['rows']} / {b['rows']} 切と入 {c(o, a)} (ログ {'同じ' if lg(o) == lg(a) else '違う'}) 入と ecn {c(a, b)} (ログ {'同じ' if a['log'] == b['log'] else '違う'}) {o['why']}/{a['why']}/{b['why']}")
