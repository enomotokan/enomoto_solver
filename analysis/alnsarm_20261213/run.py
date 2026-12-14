"""ALNSARM の計測: python run.py 名前 腕,... 種,... 問題の組 [秒]。
腕の名前の末尾 _t1 / _t4 でスレッド数を決める。腕: def (既定)・a (ENOMOTO_MIP_ALNS_ARMS=cdlpm、足した 5 本の近傍の全部入り)。秒は既定 600。
問題の組: gapb (解の悪い問題 32 問、analysis/lcgprimal_20261211/shards_gapset.json)・p58 (analysis/scipslow_20261119/shards_P.json の 58 問)・
gap0〜gap2・問題名を , で並べたもの。res_<名前>.jsonl に足し、途中から再開できる。同じ (問題, 種) の腕は続けて回す (同じ台)。
測り直し (2026-12-13): 問題の組 cd0・cd1 (cd_shards.json) と腕 cd (ENOMOTO_MIP_ALNS_ARMS=cd)。例: python run.py cd0_600 def,cd 1 cd0 600。
analysis/rrcpolish_20261213/run.py の写し (腕と、ログから拾う行だけ替えた)。結果の alns に「ALNS-CP summary」「ALNS-CP arms」の行を入れる。"""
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
    CFGS[f"a_{th}"] = dict(BASE, ENOMOTO_MIP_ALNS_ARMS="cdlpm")
    # 測り直し (lbranch・proximity を消した後、crossover・dins だけ。文字 l・p は今は効かない)
    CFGS[f"cd_{th}"] = dict(BASE, ENOMOTO_MIP_ALNS_ARMS="cd")
NAME, cfgs, seeds, pset = sys.argv[1], sys.argv[2].split(","), [int(x) for x in sys.argv[3].split(",")], sys.argv[4]
TL = float(sys.argv[5]) if len(sys.argv) > 5 else 600.0
if pset == "primalset":
    probs = json.loads((WT / "analysis/primalset_20261211/problems.json").read_text())
elif pset.startswith("shard"):
    # plan.py の分担 (gapb + p58 の 90 問を分けたもの)
    probs = json.loads((D / "shards.json").read_text())["shards"][int(pset[5:])]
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
if pset.startswith("cd"):
    # 測り直しの組 (cd_shards.json の分担 K: [問題, スレッド] の並び)。腕は末尾なしで渡す (例 def,cd)。スレッドは組ごとに付ける
    pairs = json.loads((D / "cd_shards.json").read_text())["shards"][int(pset[2:])]
    mine = [(p, f"{c}_{th}", s, TL) for p, th in pairs for s in seeds for c in cfgs]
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
    # ENOMOTO_MIP_MEMCAP の上限を固定する (2026-12-14)。c41018c1e の memcap_limit は cgroup v1 の使用量 (ページキャッシュを含む) を引くので、
    # 直前のビルドや読み込みの分だけ上限が下がり memory_limit で止まる (cd0 の初めの回で 5 行)。drop_caches は台を壊した例があり使わない
    # (HEAD5、Hmfg の台)。値は ALNSARM_MEMCAP_MB (既定 13300 = この台の cgroup の上限 13674MB から、キャッシュのないときの使用量を引いたくらい)
    env["ENOMOTO_T_MIP_MEMCAP_MB"] = os.environ.get("ALNSARM_MEMCAP_MB", "13300")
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
    blk = [l[:900] for l in lines if l.startswith("ALNS-CP summary") or l.startswith("ALNS-CP arms")][-4:]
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
        f.write(json.dumps({"problem": p, "cfg": cfg, "seed": seed, "tl": tl, "result": res, "alns": blk, "max_rss_mb": peak, "wall": wall, "shard": k,
                            "nproc": os.cpu_count(), "at": time.strftime("%H:%M:%S")}) + "\n")
    print(p, cfg, seed, res.get("status"), res.get("time"), res.get("objective"), peak, flush=True)
