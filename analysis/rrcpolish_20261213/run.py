"""RRCPOLISH の計測: python run.py 名前 腕,... 種,... 問題の組 [秒]。
問題の組は rrc8 (根の終わりで HiGHS の L (サブ MIP) だけが解を持っていた 8 問)・p58 (analysis/scipslow_20261119/shards_P.json の 58 問) か、
問題名を , で並べたもの。腕の名前の末尾 _t1 / _t4 でスレッド数を決める。秒は既定 600。res_<名前>.jsonl に足し、途中から再開できる。
analysis/lcgprimal_20261211/run.py の写し (腕と問題の組だけ替えた)。腕: def (既定)・m (RRCMORE だけ)・mr (RRCMORE + FJLCG の r の磨き)・r (磨きだけ)・p (FJLCG の p、どの暫定解も磨く)・mp (RRCMORE + p)。
問題の組に lcgproof (analysis/lcgproof_20261207 の 19 問)・gapb (解の悪い問題 32 問)・gap0〜gap2 (その 3 分け) も使える。"""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
sys.path.insert(0, str(D))
import run_miplib_benchmark as rb  # noqa: E402
RRC8 = ["cmflsp50-24-8-8", "germanrr", "icir97_tension", "milo-v12-6-r2-40-1", "momentum1", "lotsize", "dano3_5", "istanbul-no-cutoff"]
BASE = {}
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"def_{th}"] = dict(BASE)
    CFGS[f"m_{th}"] = dict(BASE, ENOMOTO_MIP_RRCMORE="1")
    CFGS[f"mr_{th}"] = dict(BASE, ENOMOTO_MIP_RRCMORE="1", ENOMOTO_MIP_FJLCG="r")
    CFGS[f"r_{th}"] = dict(BASE, ENOMOTO_MIP_FJLCG="r")
    # p (polish all): どの新しい暫定解も磨く。mp は RRCMORE と合わせる
    CFGS[f"p_{th}"] = dict(BASE, ENOMOTO_MIP_FJLCG="p")
    CFGS[f"mp_{th}"] = dict(BASE, ENOMOTO_MIP_RRCMORE="1", ENOMOTO_MIP_FJLCG="p")
    # 7 節 (FJLCG の既定が c になった後): mpc は既定の c を残した mp、mtc は磨く・続けるを Thompson で選ぶ t
    CFGS[f"mpc_{th}"] = dict(BASE, ENOMOTO_MIP_RRCMORE="1", ENOMOTO_MIP_FJLCG="cp")
    CFGS[f"mtc_{th}"] = dict(BASE, ENOMOTO_MIP_RRCMORE="1", ENOMOTO_MIP_FJLCG="ct")
    # 8 節: muc は t の始め方を「観測のない腕を先に」(最初の暫定解は磨く) にした u、mvc は u に再スタートでの統計の引き継ぎを足した v
    CFGS[f"muc_{th}"] = dict(BASE, ENOMOTO_MIP_RRCMORE="1", ENOMOTO_MIP_FJLCG="cu")
    CFGS[f"mvc_{th}"] = dict(BASE, ENOMOTO_MIP_RRCMORE="1", ENOMOTO_MIP_FJLCG="cv")
    # 9 節: dla は既定に LP の手間の数え (LPACCT) を足したもの、mic は「全整数なら LCG の探索、それ以外は推論だけ」(FJLCG=ci)
    CFGS[f"dla_{th}"] = dict(BASE, ENOMOTO_MIP_LPACCT="1")
    CFGS[f"mic_{th}"] = dict(BASE, ENOMOTO_MIP_LPACCT="1", ENOMOTO_MIP_FJLCG="ci")
    # 8.2 節 (利用者の決定 (b)): u だけ (RRCMORE なし) を既定の c と同じ台で比べる。どちらも文字を明示する
    CFGS[f"c_{th}"] = dict(BASE, ENOMOTO_MIP_FJLCG="c")
    CFGS[f"cu_{th}"] = dict(BASE, ENOMOTO_MIP_FJLCG="cu")
    # 8.2 節の続き: RRCMORE だけ (u なし) を c と比べる
    CFGS[f"cm_{th}"] = dict(BASE, ENOMOTO_MIP_FJLCG="c", ENOMOTO_MIP_RRCMORE="1")
    # 同じ比べで、取り違えで既定に入っていた LAZYPROBE (194c300e1 から直しの前まで) を切った形
    CFGS[f"cz_{th}"] = dict(BASE, ENOMOTO_MIP_FJLCG="c", ENOMOTO_MIP_LAZYPROBE="0")
    CFGS[f"cuz_{th}"] = dict(BASE, ENOMOTO_MIP_FJLCG="cu", ENOMOTO_MIP_LAZYPROBE="0")
NAME, cfgs, seeds, pset = sys.argv[1], sys.argv[2].split(","), [int(x) for x in sys.argv[3].split(",")], sys.argv[4]
TL = float(sys.argv[5]) if len(sys.argv) > 5 else 600.0
if pset == "rrc8":
    probs = RRC8
elif pset == "primalset":
    probs = json.loads((WT / "analysis/primalset_20261211/problems.json").read_text())
elif pset.startswith("shard"):
    probs = json.loads((D / "shards_primalset.json").read_text())["shards"][int(pset[5:])]
elif pset == "gapb":
    # 解の悪い問題の 32 問 (analysis/lcgprimal_20261211/shards_gapset.json の 3 分け gap0〜gap2 の全部。gapb0〜2 の計測と同じ)
    probs = [x for sh in json.loads((WT / "analysis/lcgprimal_20261211/shards_gapset.json").read_text())["shards"] for x in sh]
elif pset.startswith("gap"):
    probs = json.loads((WT / "analysis/lcgprimal_20261211/shards_gapset.json").read_text())["shards"][int(pset[3:])]
elif pset == "lcgproof":
    # analysis/lcgproof_20261207 の 19 問 (LCG の証明役の計測の組。種 1,2・300 秒で回した)
    probs = sorted({x[0] for sh in json.loads((WT / "analysis/lcgproof_20261207/shards.json").read_text())["shards"] for x in sh})
elif pset == "p58":
    probs = sorted({x[0] for s in json.loads((WT / "analysis/scipslow_20261119/shards_P.json").read_text())["shards"] for x in s})
else:
    probs = pset.split(",")
# 同じ (問題, 種) の腕は続けて回す
mine = [(p, c, s, TL) for p in probs for s in seeds for c in cfgs]
k = 0
OUT = D / f"res_{NAME}.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l); done.add((r["problem"], r["cfg"], r["seed"]))
def rss_mb(pid):
    try:
        for l in open(f"/proc/{pid}/status"):
            if l.startswith("VmRSS:"): return int(l.split()[1]) / 1024
    except OSError:
        pass
    return 0.0
def TH(cfg):
    return "1" if cfg.endswith("_t1") else "4"
STDERR_TAIL = 60
def run(cfg, seed, mps, tl):
    env = {key: v for key, v in os.environ.items() if not key.startswith("ENOMOTO_")}
    env.update(CFGS[cfg]); env["ENOMOTO_MIP_THREADS"] = TH(cfg); env["ENOMOTO_T_MIP_SEED"] = str(seed)
    env["OPENBLAS_NUM_THREADS"] = "1"
    env["ENOMOTO_MIP_TRACE_INC"] = "1"
    env["ENOMOTO_MIP_LOG"] = "1"
    t0 = time.time(); peak = 0.0
    errf = tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace")
    pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", TH(cfg)],
                          cwd=WT, env=env, stdout=subprocess.PIPE, stderr=errf, text=True)
    while pr.poll() is None:
        peak = max(peak, rss_mb(pr.pid)); time.sleep(0.5)
        if time.time() - t0 > tl + 300: pr.kill(); break
    out, _ = pr.communicate()
    try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "crash", "returncode": pr.returncode}  # noqa: BLE001
    errf.seek(0)
    lines = errf.read().splitlines()
    errf.close()
    if str(res.get("status")) == "not_solved" or str(res.get("status")).startswith("crash"):
        res["stderr_tail"] = lines[-STDERR_TAIL:]
    blk = [l[:600] for l in lines if "FJLCG r" in l or "FJLCG p" in l or "FJLCG t" in l or "RRCMORE" in l or "root reduced cost" in l][-8:]
    # 暫定解の出どころ (ログの "new incumbent ... [札]" の札ごとの数。腕 4 は札に RUINLM)
    src = {}
    for l in lines:
        if "new incumbent" in l and "[" in l:
            t = l.rsplit("[", 1)[1].rstrip("]")
            src[t] = src.get(t, 0) + 1
    res["incsrc"] = src
    # 9 節: LP の手間の数え (主のスレッド・全体・PRECHAIN のスレッド) と、FJLCG の腕の集計・推論だけの腕の数え
    res["acct"] = [l[:600] for l in lines if "LPACCT" in l or "FJLCG (PRECHAIN" in l or "FJLCG infer" in l][-12:]
    tr = [[float(t), float(z)] for _, t, z in (l.split() for l in lines if l.startswith("MIP-INC ") and len(l.split()) == 3)]
    obj = res.get("objective")
    # 履歴の値は最小化形。最大化の問題は最後の目的値と符号を合わせる (rel240c と同じ)
    if tr and isinstance(obj, (int, float)) and abs(obj + tr[-1][1]) < abs(obj - tr[-1][1]):
        tr = [[t, -z] for t, z in tr]
    res["trace"] = tr
    return res, blk, round(peak), round(time.time() - t0, 1)
for p, cfg, seed, tl in mine:
    if (p, cfg, seed) in done: continue
    for attempt in range(5):
        try: mps = rb.fetch(p, WT / ".miplib_cache"); break
        except Exception as e: err = e; time.sleep(30)  # noqa: BLE001
    else:
        with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "cfg": cfg, "seed": seed, "result": {"status": "fetch_error", "error": str(err)[:200]}}) + "\n")
        continue
    res, blk, peak, wall = run(cfg, seed, mps, tl)
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "cfg": cfg, "seed": seed, "tl": tl, "result": res, "lcgp": blk, "max_rss_mb": peak, "wall": wall, "shard": k,
                            "nproc": os.cpu_count(), "at": time.strftime("%H:%M:%S")}) + "\n")
    print(p, cfg, seed, res.get("status"), res.get("time"), res.get("objective"), peak, flush=True)
