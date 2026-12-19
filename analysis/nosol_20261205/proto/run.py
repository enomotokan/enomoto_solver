"""(3 回目、2026-12-06) r3t・r3g: ROOTFJ p を最初の解で止める形にした版で、既定 (ROOTFJ=k が既定) の腕 d3 と p3 (ENOMOTO_MIP_ROOTFJ=kp) を比べる。
- r3t: 型 T の 5 問、1T・600 秒・種 1。ログは logs/ に置く。
- r3g: 見張りの集合 19 問、1T・60 秒・種 1〜3。ログは残さない。
結果は res_r3.jsonl (腕の名前は「d3_s種」「p3_s種」)。
候補 1 (ENOMOTO_MIP_ROOTFJ)・候補 2 (ENOMOTO_MIP_CUTHARD) の試作の確かめ (2026-12-05): python run.py {ab|guard|c|t|guardp} (止めても同じコマンドで続きから)。
- ab: 型 A・B の 6 問 (jarama・ns1644855・rail01・rail02・gfd は 4T、s100 は 1T。nosol の計測と同じスレッド数)、600 秒・種 1、腕 4 つ。
  ログは logs/ に gzip で置く (3 MB を超えたら最初の 4000 行と最後の 1000 行だけ)。
- guard: pset2 の見張りの集合 (guard.json) の 22 問、1T・4T、60 秒・種 1、腕 4 つ。ログは残さない。
- c (2 回目): 型 C の 9 問、4T・600 秒・種 1、腕 def と k (ENOMOTO_MIP_ROOTFJ=k)。ログは logs/ に置く。
- t (2 回目): 型 T の 5 問、1T・600 秒・種 1、腕 def と p (ENOMOTO_MIP_ROOTFJ=p、持ち時間を「良くなっている間だけ」に直した形)。ログは logs/ に置く。
- guardp (2 回目): 見張りの集合の 1T の d2 (既定、p と同じ版で回し直す) と p の腕。結果は res_guard.jsonl に足す。
  p0 は p の最初の形 (窓を待ち切る) の行 (そのときは既定の腕を def の行で比べた)。t も同じく d2 を足す。
腕: def (既定)、cut (ENOMOTO_MIP_CUTHARD=1)、fj (ENOMOTO_MIP_ROOTFJ=1、k と p)、both (両方)。ほかの ENOMOTO_ は外す。ソルバーは同時に 1 つ。結果は res_{ab|guard}.jsonl。"""
import gzip, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
ARMS = {"def": {}, "d2": {}, "k": {"ENOMOTO_MIP_ROOTFJ": "k"}, "p": {"ENOMOTO_MIP_ROOTFJ": "p"}, "cut": {"ENOMOTO_MIP_CUTHARD": "1"}, "fj": {"ENOMOTO_MIP_ROOTFJ": "1"}, "both": {"ENOMOTO_MIP_CUTHARD": "1", "ENOMOTO_MIP_ROOTFJ": "1"}}
which = sys.argv[1]
for sd in (1, 2, 3):
    ARMS[f"d3_s{sd}"] = {"ENOMOTO_T_MIP_SEED": str(sd)}
    ARMS[f"p3_s{sd}"] = {"ENOMOTO_T_MIP_SEED": str(sd), "ENOMOTO_MIP_ROOTFJ": "kp"}
if which == "r3t":
    JOBS = [(p, 1, a, 600) for p in ["cmflsp50-24-8-8", "csched008", "germanrr", "irish-electricity", "rd-rplusc-21"] for a in ("d3_s1", "p3_s1")]
elif which == "r3g":
    G = json.loads((WT / "analysis/pset2_20261205/guard.json").read_text())["problems"]
    JOBS = [(g["problem"], 1, f"{a}_s{sd}", 60) for sd in (1, 2, 3) for g in G for a in ("d3", "p3")]
elif which == "ab":
    JOBS = [(p, th, a, 600) for p, th in [("neos-5104907-jarama", 4), ("ns1644855", 4), ("s100", 1), ("rail01", 4), ("rail02", 4), ("gfd-schedulen180f7d50m30k18", 4)] for a in ARMS]
elif which == "c":
    JOBS = [(p, 4, a, 600) for p in ["bab2", "bab6", "cryptanalysiskb128n5obj16", "highschool1-aigio", "neos-1354092", "ns1952667", "peg-solitaire-a3", "supportcase22", "triptim1"] for a in ("def", "k")]
elif which == "t":
    JOBS = [(p, 1, a, 600) for p in ["cmflsp50-24-8-8", "csched008", "germanrr", "irish-electricity", "rd-rplusc-21"] for a in ("def", "d2", "p")]
elif which == "guardp":
    G = json.loads((WT / "analysis/pset2_20261205/guard.json").read_text())["problems"]
    JOBS = [(g["problem"], 1, a, 60) for g in G for a in ("d2", "p")]
else:
    G = json.loads((WT / "analysis/pset2_20261205/guard.json").read_text())["problems"]
    JOBS = [(g["problem"], th, a, 60) for g in G for th in (1, 4) for a in ARMS]
OUT = D / f"res_{'guard' if which == 'guardp' else 'r3' if which.startswith('r3') else which}.jsonl"; LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
W = Path("/home/user/nosolwork/proto"); W.mkdir(parents=True, exist_ok=True)
done = {(r["problem"], r["threads"], r["arm"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
HEAD = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
def keep(f):
    b = f.read_bytes(); z = gzip.compress(b)
    if len(z) > 3 << 20:
        ls = b.decode(errors="replace").splitlines()
        z = gzip.compress(("\n".join(ls[:4000] + [f"---- {len(ls) - 5000} 行を略 ----"] + ls[-1000:]) + "\n").encode())
    (LOGS / (f.name + ".gz")).write_bytes(z); f.unlink()
for p, th, arm, tl in JOBS:
    if (p, th, arm) in done: continue
    mps = rb.fetch(p, WT / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS=str(th), ENOMOTO_T_MIP_SEED="1"); env.update(ARMS[arm])
    if which in ("ab", "c", "t", "r3t"): env.update(ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_TRACE_INC="1")
    logf = W / f"{p}_t{th}_{arm}.log"
    t0 = time.time()
    with open(logf, "w") as lf:
        pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", str(th)],
                              cwd=WT, env=env, stdout=subprocess.PIPE, stderr=lf, text=True)
        try: out, _ = pr.communicate(timeout=tl + 300)
        except subprocess.TimeoutExpired: pr.kill(); out, _ = pr.communicate()
        lf.write(out)
    try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "crash", "returncode": pr.returncode}  # noqa: BLE001
    if which in ("ab", "c", "t", "r3t"): keep(logf)
    else: logf.unlink()
    res.pop("trace", None) if which.startswith("guard") or which == "r3g" else None
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "threads": th, "arm": arm, "tl": tl, "result": res, "wall": round(time.time() - t0, 1), "head": HEAD,
                            "cpu": open("/proc/cpuinfo").read().split("model name\t: ")[1].split("\n")[0], "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
    print(p, th, arm, res.get("status"), res.get("objective"), res.get("time"), flush=True)
