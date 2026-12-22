"""prepass1 の 4: 前処理の段ごとの秒を P58 + gapsplit の 124 問 (probs_q4.json) で数える。
  python3 q4.py [lo:hi] → res_q4.jsonl・logs/q4/<問題>.log.gz
1T・種 1。`ENOMOTO_MIP_DEBUG_PRETIME=stop` (根の前で止める)・`ENOMOTO_MIP_LOG=1`・`ENOMOTO_MIP_SYMPROF=1`。1 問の上限は 600 秒 (外から 660 秒で止める)。
同じ問題は飛ばすので、止めても同じコマンドで続きから回る。"""
import gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
LOGS = D / "logs" / "q4"; LOGS.mkdir(parents=True, exist_ok=True); OUT = D / "res_q4.jsonl"
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_PRETIME="stop", ENOMOTO_MIP_SYMPROF="1")
GITDIR = Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARK = GITDIR / "measuring"
SRC = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()


def parse(err):
    r = {}
    m = re.search(r"^PRETIME total=([0-9.]+).*$", err, re.M)
    if m:
        r["pretime"] = float(m[1])
        for k, v in re.findall(r" ([a-z_0-9]+(?:@re)?)=([0-9.]+)/", m[0]):
            r.setdefault("st", {})[k] = float(v)
    r["p_pass"] = [(float(a), float(b), float(c), int(d)) for a, b, c, d in re.findall(r"PRELCG P pass \d+: probed \d+ of \d+ \(([0-9.]+)s.*?propagation ([0-9.]+)s.*?enumeration ([0-9.]+)s.*?units (\d+)", err)]
    r["reprobe"] = [float(x) for x in re.findall(r"ORBPP_REPROBE: .*\(([0-9.]+)s\)", err)]
    m = re.search(r"MIP: symmetry: (?:\d+ generators.*?|none )\(([0-9.]+)s.*?detect ([0-9.]+)s", err)
    if m: r["sym_line"] = (float(m[1]), float(m[2]))
    r["rowsymh"] = [float(x) for x in re.findall(r"ROWSYMH G_row for the heuristic: \d+ generators \(([0-9.]+)s\)", err)]
    r["front"] = [float(x) for x in re.findall(r"SYMPRE probe: .*?\(([0-9.]+)s", err)]
    m = re.search(r"^MIP: SYMPROF.*$", err, re.M)
    if m: r["symprof"] = m[0][:400]
    m = re.search(r"free=(\d+)", err)
    if m: r["free"] = int(m[1])
    return r


if __name__ == "__main__":
    probs = json.load(open(D / "probs_q4.json"))
    if len(sys.argv) > 1:
        lo, hi = (int(x) if x else None for x in sys.argv[1].split(":")); probs = probs[lo:hi]
    done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()
    MARK.write_text(f"pid {os.getpid()}\nwhat prepass1 q4\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    try:
        for p in probs:
            if p in done: continue
            try: mps = rb.fetch(p, WT / ".miplib_cache")
            except Exception as e:
                print(p, "fetch failed", e, flush=True); continue
            t0 = time.time()
            try:
                pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "600", "--threads", "1"],
                                    env=env0, capture_output=True, text=True, timeout=660)
                err, stopped = pr.stderr, False
            except subprocess.TimeoutExpired as e:
                err = e.stderr.decode() if isinstance(e.stderr, bytes) else (e.stderr or ""); stopped = True
            with gzip.open(LOGS / f"{p}.log.gz", "wt") as f: f.write(err)
            r = dict(problem=p, stopped=stopped, wall=round(time.time() - t0, 1), src=SRC, at=time.strftime("%m-%d %H:%M:%S"), **parse(err))
            with open(OUT, "a") as f: f.write(json.dumps(r, ensure_ascii=False) + "\n")
            print(p, r.get("pretime"), "sym", r.get("st", {}).get("sym"), "reprobe", r.get("reprobe"), flush=True)
    finally:
        try:
            if MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
        except OSError: pass
