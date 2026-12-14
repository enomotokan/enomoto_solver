"""LCGPRIMAL の計測: python run.py 名前 腕,... 種,... 問題の組 [秒]。
問題の組は primalset (analysis/primalset_20261211/problems.json の 56 問)・shard0〜shard3 (その 4 分け、shards_primalset.json)・p58 (analysis/scipslow_20261119/shards_P.json の 58 問)・lcgproof (analysis/lcgproof_20261207 の 19 問) か、問題名を , で並べたもの。
腕の名前の末尾 _t1 / _t4 でスレッド数を決める (cfg は下の CFGS)。秒は既定 600。res_<名前>.jsonl に足し、途中から再開できる。ソルバーは同時に 1 つ。
blocklns_20261211/run.py の写し: OPENBLAS_NUM_THREADS=1、暫定解の履歴を result.trace (rel240c・primalset と同じ形)、
stderr の "LCGPRIMAL"・"RUINLM" を含む行 (最後の 6 行) を "lcgp" に、暫定解の出どころの札ごとの数を result.incsrc に残す
(ENOMOTO_MIP_LOG=1 を付けるが解き方は変えない)。"""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
sys.path.insert(0, str(D))
import run_miplib_benchmark as rb  # noqa: E402
BASE = {}
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"def_{th}"] = dict(BASE)
    CFGS[f"p_{th}"] = dict(BASE, ENOMOTO_MIP_LCGPRIMAL="p")
    CFGS[f"b_{th}"] = dict(BASE, ENOMOTO_MIP_LCGPRIMAL="b")
    CFGS[f"c_{th}"] = dict(BASE, ENOMOTO_MIP_LCGPRIMAL="c")
    CFGS[f"pc_{th}"] = dict(BASE, ENOMOTO_MIP_LCGPRIMAL="pc")
    CFGS[f"bn_{th}"] = dict(BASE, ENOMOTO_MIP_LCGPRIMAL="bn")
    CFGS[f"cn_{th}"] = dict(BASE, ENOMOTO_MIP_LCGPRIMAL="cn")
    # def2: 腕 4 の計測で取り直す既定 (dec7a4df6 以後の版。8d384971d の def と分ける)
    CFGS[f"def2_{th}"] = dict(BASE)
    # 15 節: tainted な探索役の守り (既定) と前の形
    CFGS[f"tgon_{th}"] = dict(BASE)
    CFGS[f"tgoff_{th}"] = dict(BASE, ENOMOTO_MIP_TAINTGUARD="0")
    # 15 節: 打ち切りを締めない解の葉を良い解がない葉として扱う (試作 TAINTSOL)
    CFGS[f"ts_{th}"] = dict(BASE, ENOMOTO_MIP_TAINTSOL="1")
    # 14 節の GAPALLOC: a (取り分の中の腕の選び)、1 (段 1)
    CFGS[f"a_{th}"] = dict(BASE, ENOMOTO_MIP_GAPALLOC="a")
    CFGS[f"ga1_{th}"] = dict(BASE, ENOMOTO_MIP_GAPALLOC="1")
    CFGS[f"gab_{th}"] = dict(BASE, ENOMOTO_MIP_GAPALLOC="b")
    # 14 節: b の成果をギャップの縮みと木の重みの減りの半分ずつに (利用者の案)
    CFGS[f"gabh_{th}"] = dict(BASE, ENOMOTO_MIP_GAPALLOC="bh")
    # 17 節: b に Local-MIP 単独の腕を足す (改善の手を一つの腕の集まりにする段の始め)
    CFGS[f"gabl_{th}"] = dict(BASE, ENOMOTO_MIP_GAPALLOC="bl")
    # 17 節: 2 段の選び (上の段 木 / 改善の集まり、下の段 改善の腕を相対改善 ÷ 手間で)
    CFGS[f"gab2_{th}"] = dict(BASE, ENOMOTO_MIP_GAPALLOC="b2")
    CFGS[f"gab2r_{th}"] = dict(BASE, ENOMOTO_MIP_GAPALLOC="b2r")
    # 17 節: b2 の下の段に腕 7 前段つき大近傍探索 (FK7C の SUBLCG の前段を、その 1 回だけ)
    CFGS[f"gab2f_{th}"] = dict(BASE, ENOMOTO_MIP_GAPALLOC="b2f")
    # 16 節: PRECHAIN のスレッドを暫定解の後に FJLCG へ移す (磨きの巡、FJLCG=c)
    CFGS[f"fc_{th}"] = dict(BASE, ENOMOTO_MIP_FJLCG="c")
    # 17 節: GAPALLOC 段 2 の始め (木・LCG の 2 腕を Thompson で、物差しは LCGTHREAD の g・u)。gu は物差しだけ替えた比べの相手
    CFGS[f"gu_{th}"] = dict(BASE, ENOMOTO_MIP_LCGTHREAD="efizowgu")
    CFGS[f"gm_{th}"] = dict(BASE, ENOMOTO_MIP_GAPALLOC="m", ENOMOTO_MIP_LCGTHREAD="efizowgu")
    CFGS[f"gmn_{th}"] = dict(BASE, ENOMOTO_MIP_GAPALLOC="mn", ENOMOTO_MIP_LCGTHREAD="efizowgu")
    CFGS[f"gmni_{th}"] = dict(BASE, ENOMOTO_MIP_GAPALLOC="mni", ENOMOTO_MIP_LCGTHREAD="efizowgu")
    # 17 節: s (4T の木の切れを伸び縮み) と c (単位によらない率の事後で腕を選ぶ)
    CFGS[f"mns_{th}"] = dict(BASE, ENOMOTO_MIP_GAPALLOC="mns", ENOMOTO_MIP_LCGTHREAD="efizowgu")
    CFGS[f"mnsc_{th}"] = dict(BASE, ENOMOTO_MIP_GAPALLOC="mnsc", ENOMOTO_MIP_LCGTHREAD="efizowgu")
    CFGS[f"b2c_{th}"] = dict(BASE, ENOMOTO_MIP_GAPALLOC="b2c")
    # 17 節: e (LCG の腕の成果に、学んだ節の除いた空間を足す)
    CFGS[f"b2ce_{th}"] = dict(BASE, ENOMOTO_MIP_GAPALLOC="b2ce")
    # 17 節: 木の終わりの手渡し (ENOMOTO_MIP_POOLDON の p)
    CFGS[f"pd_{th}"] = dict(BASE, ENOMOTO_MIP_POOLDON="p")
    # 17 節: PARSB の q (強分枝の子を組の終わりを待たずに途切れなく解く)
    CFGS[f"sbq_{th}"] = dict(BASE, ENOMOTO_MIP_PARSB="1q")
    # 同じ cfg を q の直し (木の中の作業のスレッドを待っている木のスレッドの数までにする) の版で回す名前
    CFGS[f"sbq2_{th}"] = dict(BASE, ENOMOTO_MIP_PARSB="1q")
    # 2026-12-14 から q が既定。q なしの前の形
    CFGS[f"sbold_{th}"] = dict(BASE, ENOMOTO_MIP_PARSB="1")
    CFGS[f"r_{th}"] = dict(BASE, ENOMOTO_MIP_LCGPRIMAL="r")
    CFGS[f"pcr_{th}"] = dict(BASE, ENOMOTO_MIP_LCGPRIMAL="pcr")
    CFGS[f"ro_{th}"] = dict(BASE, ENOMOTO_MIP_LCGPRIMAL="ro")
    CFGS[f"ra_{th}"] = dict(BASE, ENOMOTO_MIP_LCGPRIMAL="ra")
    CFGS[f"rao_{th}"] = dict(BASE, ENOMOTO_MIP_LCGPRIMAL="rao")
    # 13 節: 腕 4 の直し方に「伝播 → Local-MIP」「伝播 → FJ」を足す (印 g)
    CFGS[f"rg_{th}"] = dict(BASE, ENOMOTO_MIP_LCGPRIMAL="rg")
NAME, cfgs, seeds, pset = sys.argv[1], sys.argv[2].split(","), [int(x) for x in sys.argv[3].split(",")], sys.argv[4]
TL = float(sys.argv[5]) if len(sys.argv) > 5 else 600.0
if pset == "primalset":
    probs = json.loads((WT / "analysis/primalset_20261211/problems.json").read_text())
elif pset.startswith("shard"):
    probs = json.loads((D / "shards_primalset.json").read_text())["shards"][int(pset[5:])]
elif pset.startswith("gap"):
    probs = json.loads((D / "shards_gapset.json").read_text())["shards"][int(pset[3:])]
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
    blk = [l[:600] for l in lines if "LCGPRIMAL" in l or "RUINLM" in l][-6:]
    # 暫定解の出どころ (ログの "new incumbent ... [札]" の札ごとの数。腕 4 は札に RUINLM)
    src = {}
    for l in lines:
        if "new incumbent" in l and "[" in l:
            t = l.rsplit("[", 1)[1].rstrip("]")
            src[t] = src.get(t, 0) + 1
    res["incsrc"] = src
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
