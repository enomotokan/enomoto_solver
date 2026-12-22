"""試作 ENOMOTO_MIP_PLUNGEDEEP (l・t・r) と既定を並べる (analysis/plunge_20261222/README.md)。
使い方 (リポジトリの根から): python3 analysis/plunge_20261222/run.py 出力.jsonl 問題[,問題...] 腕[,腕...] 種[,種...] [スレッド数 (1)]
  問題を「問題@種」と書けば、その (問題, 種) だけを回す (種の引数は使わない)。
- 腕: def (既定)、l・t・r (ENOMOTO_MIP_PLUNGEDEEP の値)。
- 版は環境変数 WT (既定 /home/user/es_pd) の作業木の python/ を PYTHONPATH にして読む。問題は WT・主の作業木・es_coll の .miplib_cache から探し、なければ取ってくる。
- 同じ (問題, 種) の腕は続けて回す (種ごとに腕の順をずらす)。済んだ (問題, 腕, 種, スレッド) は飛ばすので、止めても同じコマンドで続きから回る。
- ENOMOTO_MIP_LOG=1 で回し、PLUNGEDEEP の行 (潜りの本数・終わり方・腕・開いたノードの最大) と MIP-INC (最初の解・最後の改善の時刻) を行に入れる。
  ログは logs/ (gzip、コミットしない)。時間の上限は環境変数 TL (既定 600)。"""
import gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = Path(os.environ.get("WT", "/home/user/es_pd"))
TL = float(os.environ.get("TL", "600"))
OUT = Path(sys.argv[1]); PS = sys.argv[2].split(","); ARMS = sys.argv[3].split(","); SEEDS = [int(s) for s in sys.argv[4].split(",")]
TH = int(sys.argv[5]) if len(sys.argv) > 5 else 1
(D / "logs").mkdir(exist_ok=True)
sys.path.insert(0, str(D.parents[1] / "scripts"))
commit = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        if r["result"].get("status") != "crash":
            done.add((r["problem"], r["arm"], r["seed"], r["threads"]))


def find(p):
    for c in [WT / ".miplib_cache", D.parents[1] / ".miplib_cache", Path("/home/user/es_coll/.miplib_cache")]:
        if (c / f"{p}.mps").exists():
            return c / f"{p}.mps"
    import run_miplib_benchmark as rb  # noqa: E402
    return rb.fetch(p, D.parents[1] / ".miplib_cache")


def parse(err):
    pd = {}
    for l in err.splitlines():
        m = re.match(r"MIP: PLUNGEDEEP: mode (\S), dives (\d+), ended by nodes (\d+) depth (\d+) bound (\d+) infeasible leaf (\d+) pruned (\d+) other (\d+); chosen sibling (\d+) queue (\d+), no sibling (\d+); open max (\d+)", l)
        if m:
            v = [int(x) for x in m.groups()[1:]]
            pd = dict(zip(["dives", "cut_nodes", "cut_depth", "cut_bound", "leaf_inf", "pruned", "other", "ch_sib", "ch_queue", "no_sib", "open_max"], v))
        elif l.startswith("MIP: PLUNGEDEEP arms"):
            pd["arms"] = l.split(": ", 2)[-1] if l.count(": ") >= 2 else l
        elif l.startswith("MIP: PLUNGEDEEP by start depth"):
            pd["by_depth"] = l.split(":", 2)[2].strip()
        elif l.startswith("MIP: PLUNGEDEEP phi by start depth"):
            pd["phi_by_depth"] = l.split(":", 2)[2].strip()
        elif l.startswith("MIP: PLUNGEDEEP phi:"):
            pd["phi"] = l.split(": ", 2)[-1]
    inc = [(float(a), float(b)) for _, a, b in (l.split() for l in err.splitlines() if l.startswith("MIP-INC ") and len(l.split()) == 3)]
    return pd, inc


for item in PS:
    # 「問題@種」なら、その (問題, 種) だけ (台を (問題, 種) ごとに分ける用、shards.txt)
    p, seeds = (item.split("@")[0], [int(item.split("@")[1])]) if "@" in item else (item, SEEDS)
    mps = find(p)
    for s in seeds:
        k = s % len(ARMS)
        for a in ARMS[k:] + ARMS[:k]:
            if (p, a, s, TH) in done:
                continue
            env = {kk: v for kk, v in os.environ.items() if not kk.startswith("ENOMOTO_")}
            env.update(PYTHONPATH=str(WT / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_THREADS=str(TH), ENOMOTO_T_MIP_SEED=str(s),
                       ENOMOTO_MIP_TRACE_INC="1", ENOMOTO_MIP_LOG="1")
            if a != "def":
                env["ENOMOTO_MIP_PLUNGEDEEP"] = a
            # Φ の段 1: PD_TRACE があれば 1 回ごとの行を logs/ に書き (終わったら gz にする)
            tr = D / "logs" / f"{p}_{a}_s{s}_t{TH}.trace"
            if os.environ.get("PD_TRACE"):
                env["ENOMOTO_MIP_PLUNGEDEEP_TRACE"] = str(tr)
            t0 = time.time()
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(int(TL)), "--threads", str(TH)],
                                cwd="/", env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            js = [l for l in pr.stdout.splitlines() if l.startswith("{")]
            res = json.loads(js[-1]) if js else {"status": "crash", "returncode": pr.returncode, "err": pr.stderr[-400:]}
            res.pop("x", None); res.pop("trace", None)
            pd, inc = parse(pr.stderr)
            if tr.exists():
                with open(tr, "rb") as fi, gzip.open(str(tr) + ".gz", "wb") as fo:
                    fo.write(fi.read())
                tr.unlink()
            with gzip.open(D / "logs" / f"{p}_{a}_s{s}_t{TH}.err.gz", "wt") as f:
                f.write(pr.stderr)
            rec = {"problem": p, "arm": a, "seed": s, "threads": TH, "tl": TL, "result": res, "pd": pd,
                   "first_sol": inc[0] if inc else None, "last_imp": inc[-1] if inc else None, "n_inc": len(inc),
                   "commit": commit, "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}
            with open(OUT, "a") as f:
                f.write(json.dumps(rec) + "\n")
            print(p, a, s, res.get("status"), res.get("objective"), round(res.get("time") or 0, 1), res.get("nodes"),
                  "dives", pd.get("dives"), "first", inc[0][0] if inc else None, "last", inc[-1][0] if inc else None, flush=True)
print("ALLDONE")
