"""木と並行に走る LCG の打ち切り値の直し (ENOMOTO_MIP_LCGTHREAD の `z`・`o`) を、直す前 (`efi`) と比べる:
SCC_SRC=<コミット> python analysis/lcgcut_20261207/run.py [設定,...] [スレッド数,...] [種,...] [上限秒 (既定 300)]
- 問題は analysis/lcgproof_20261207/picked.json (Gzru が選んだ証明が主の 19 問)。(問題, スレッド数, 種) ごとに設定を続けて回す (同じ機械の同じころに並べるため)。結果は res.jsonl に 1 行ずつ足す。
- 止めても同じコマンドで続きから回る (同じ (問題, 設定, スレッド数, 種, 版) の行があれば飛ばす)。
- 1 回の求解は scripts/run_miplib_benchmark.py --worker-ours、上限 + 300 秒で打ち切り。stderr から次を結果に残す:
  LCGTHREAD の行 (最後の求解のもの。打ち切り値の遅れ lim_*、閉じた時刻 closed_at など)。暫定解の履歴は result.trace
  (ENOMOTO_MIP_TRACE_INC)。ログは logs/ (コミットしない)。"""
import gzip, json, os, re, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402

CFGS = {
    "old": {"ENOMOTO_MIP_LCGTHREAD": "efi"},
    "new": {},
    "z": {"ENOMOTO_MIP_LCGTHREAD": "efiz"},
    "o": {"ENOMOTO_MIP_LCGTHREAD": "efio"},
}
PROBS = [r["problem"] for r in json.loads((D.parent / "lcgproof_20261207/picked.json").read_text())["picked"]]
SRC = os.environ.get("SCC_SRC", "?")
cfgs = sys.argv[1].split(",") if len(sys.argv) > 1 else ["old", "new"]
ths = sys.argv[2].split(",") if len(sys.argv) > 2 else ["4"]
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
    lt = [l for l in err.splitlines() if l.startswith("LCGTHREAD: {")]
    try: lcg = json.loads(lt[-1][len("LCGTHREAD: "):]) if lt else None
    except Exception: lcg = None  # noqa: BLE001
    if lcg and len(lt) > 1:
        lcg["n_reports"] = len(lt)
        for k in ("lim_delays",): lcg[k + "_all"] = sum(json.loads(l[len("LCGTHREAD: "):]).get(k, 0) for l in lt)
    closed = next((l.strip()[:200] for l in err.splitlines() if "LCGTHREAD: closed at" in l), None)
    tr = [[float(t), float(z)] for _, t, z in (l.split() for l in err.splitlines() if l.startswith("MIP-INC ") and len(l.split()) == 3)]
    return {"lcg": lcg, "lcg_closed_line": closed, "trace": tr}


def run(cfg, th, seed, mps):
    env = {key: v for key, v in os.environ.items() if not key.startswith("ENOMOTO_")}
    env.update(CFGS[cfg]); env["ENOMOTO_MIP_THREADS"] = th; env["ENOMOTO_T_MIP_SEED"] = str(seed)
    env["ENOMOTO_MIP_LOG"] = "1"; env["ENOMOTO_MIP_TRACE_INC"] = "1"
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
                print(p, cfg, th, seed, res.get("status"), res.get("time"), (res.get("lcg") or {}).get("lim_delay_avg"), flush=True)
