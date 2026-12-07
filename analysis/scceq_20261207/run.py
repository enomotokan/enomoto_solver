"""試作 ENOMOTO_MIP_SCCEQ (強連結成分による同値の代入) を、既定・PRELCG=A のそれぞれに入れたものと比べる:
SCC_SRC=<コミット> python analysis/scceq_20261207/run.py [設定,...] [スレッド数,...] [種,...] [上限秒 (既定 300)]
- 問題は親の指定の 8 問。(問題, スレッド数, 種) ごとに設定を続けて回す (同じ機械の同じころに並べるため)。結果は res.jsonl に 1 行ずつ足す。
- 止めても同じコマンドで続きから回る (同じ (問題, 設定, スレッド数, 種, 版) の行があれば飛ばす)。
- 1 回の求解は scripts/run_miplib_benchmark.py --worker-ours、上限 + 300 秒で打ち切り。stderr から次を結果に残す:
  対称性の行 (生成元の数・秒)、SCCEQ の合計の行 (同値・固定・捨てた組)、プロービングが見つけていない同値の数の和、
  対称性の検出の前の最後の前処理の行の自由な列の数、PRELCG の合計の行。ログは logs/ (コミットしない)。"""
import gzip, json, os, re, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402

CFGS = {
    "def": {},
    "scc": {"ENOMOTO_MIP_SCCEQ": "1"},
    "A": {"ENOMOTO_MIP_PRELCG": "A"},
    "Ascc": {"ENOMOTO_MIP_PRELCG": "A", "ENOMOTO_MIP_SCCEQ": "1"},
}
PROBS = ["bnatt400", "bnatt500", "chromaticindex512-7", "noswot", "timtab1", "mzzv42z", "air04", "neos8"]
SRC = os.environ.get("SCC_SRC", "?")
cfgs = sys.argv[1].split(",") if len(sys.argv) > 1 else list(CFGS)
ths = sys.argv[2].split(",") if len(sys.argv) > 2 else ["1", "4"]
seeds = [int(s) for s in sys.argv[3].split(",")] if len(sys.argv) > 3 else [1, 2]
TL = int(sys.argv[4]) if len(sys.argv) > 4 else 300
OUT = D / "res.jsonl"
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)

done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if not l.strip(): continue
        r = json.loads(l)
        if r["result"].get("status") not in ("crash", "fetch_error"):
            done.add((r["problem"], r["cfg"], r["threads"], r["seed"], r["src"]))


def parse(err):
    sym = next((l.strip()[:200] for l in err.splitlines() if l.startswith("MIP: symmetry: ") and (" generators, " in l or ": none (" in l)), None)
    tot = next((l.strip() for l in err.splitlines() if l.startswith("MIP: SCCEQ: total")), None)
    fresh = sum(int(m.group(1)) for m in re.finditer(r"SCCEQ probing applied: (\d+) of", err))
    prelcg = sum(int(m.group(1)) for m in re.finditer(r"MIP: SCCEQ PRELCG: .*?equivalences (\d+)", err))
    head = err.split("MIP: symmetry:")[0]
    cols = [int(m.group(1)) for m in re.finditer(r"free columns \d+ -> (\d+)", head)]
    pl = next((l.strip()[:300] for l in err.splitlines() if l.startswith("MIP: PRELCG: carried")), None)
    return {"sym": sym, "scc_total": tot, "scc_fresh_probe": fresh, "scc_prelcg_equiv": prelcg, "free_cols_pre": cols[-1] if cols else None, "prelcg": pl}


def run(cfg, th, seed, mps):
    env = {key: v for key, v in os.environ.items() if not key.startswith("ENOMOTO_")}
    env.update(CFGS[cfg]); env["ENOMOTO_MIP_THREADS"] = th; env["ENOMOTO_T_MIP_SEED"] = str(seed)
    env["ENOMOTO_MIP_LOG"] = "1"
    t0 = time.time(); killed = False
    with tempfile.TemporaryFile("w+") as ef:
        pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", th],
                              cwd=WT, env=env, stdout=subprocess.PIPE, stderr=ef, text=True)
        while pr.poll() is None:
            time.sleep(0.5)
            if time.time() - t0 > TL + 300: pr.kill(); killed = True; break
        out, _ = pr.communicate()
        ef.seek(0); err = ef.read()
    try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "killed" if killed else "crash", "returncode": pr.returncode}  # noqa: BLE001
    res.update(parse(err))
    return res, err, round(time.time() - t0, 1)


for th in ths:
    for seed in seeds:
        for p in PROBS:
            for cfg in cfgs:
                if (p, cfg, th, seed, SRC) in done: continue
                mps = rb.fetch(p, WT / ".miplib_cache")
                res, err, wall = run(cfg, th, seed, mps)
                with gzip.open(LOGS / f"{p}_{cfg}_t{th}_s{seed}_{SRC}.log.gz", "wt") as fo: fo.write(err)
                with open(OUT, "a") as f:
                    f.write(json.dumps({"problem": p, "cfg": cfg, "threads": th, "seed": seed, "tl": TL, "src": SRC, "result": res, "wall": wall,
                                        "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
                print(p, cfg, th, seed, res.get("status"), res.get("time"), res.get("scc_total"), flush=True)
