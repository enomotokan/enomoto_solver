"""worse_primal (rel240d で既定の解が HiGHS・SCIP より大きく悪い 9 問の調べ、HEAD5 の依頼 2026-12-11) の回し役。
今の先端の既定 (ours) と HiGHS 1.16.1・SCIP 10.0.2 を、ログを全部残して 600 秒・種 1 で回す。
使い方 (リポジトリの根から): python analysis/worse_primal_20261211/run.py <組の名前> [並べて回す本数]
  組は JOBS のキー。並べて回す本数 (既定 1) は 1T 同士を 2 本ずつ並べるとき用 (4 コアの台で 2 本まで)。
結果は res.jsonl (済んだ組は飛ばす)、ログは logs/<問題>_<腕>.log (コミットしない)。
ours のログには ENOMOTO_MIP_TRACE_INC=1 の `MIP-INC 秒 値` が入る。HiGHS は ENOMOTO_BENCH_HIGHS_LOG=1、SCIP は ENOMOTO_BENCH_SCIP_LOG=1。"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parent.parent
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
TL = 600
JOBS = {
    "t1": [(p, c) for p in ("neos-2746589-doon", "rd-rplusc-21", "map16715-04", "splice1k1", "eilA101-2") for c in ("ours_t1", "highs_t1")]
          + [("rd-rplusc-21", "scip_t1")],
    # 2026-12-11 追加 (HEAD5、rel240d の 2 回目の一覧から。解の側だけ。nursesched・app1-2 の下界は H7if が見る)
    "t1b": [(p, c) for p in ("supportcase10", "nursesched-medium-hint03", "app1-2") for c in ("ours_t1", "highs_t1")] + [("app1-2", "scip_t1")],
    "log1b": [(p, "ourslog_t1") for p in ("supportcase10", "nursesched-medium-hint03", "app1-2")],
    "log1": [(p, "ourslog_t1") for p in ("neos-2746589-doon", "rd-rplusc-21", "map16715-04", "splice1k1")],
    "log4": [(p, "ourslog_t4") for p in ("bab2", "neos-848589", "map10", "supportcase12")],
    "t4": [(p, c) for p in ("bab2", "neos-848589", "map10", "supportcase12") for c in ("ours_t4", "highs_t4")],
    # 2026-12-11 追加 (HEAD5、rel240d の 3 回目の一覧から。どれも 1T)
    "t1c": [(p, c) for p in ("neos-5107597-kakapo", "cmflsp50-24-8-8", "neos-5188808-nattai") for c in ("ours_t1", "highs_t1", "ourslog_t1")]
           + [("neos-5107597-kakapo", "scip_t1")],
    # 2026-12-11 夜 追加 (HEAD5、rel240d の 4 回目の一覧。momentum1 は FINALCHK の直し ff87ed0ee で直っている見込み、まず先端で確かめる)
    "t1d": [(p, c) for p in ("momentum1", "atlanta-ip", "traininstance2", "bppc4-08") for c in ("ours_t1", "ourslog_t1")]
           + [(p, "highs_t1") for p in ("atlanta-ip", "traininstance2", "bppc4-08")],
    "t4d": [(p, c) for p in ("atlanta-ip", "traininstance2") for c in ("ours_t4", "highs_t4")],
    # 2026-12-12 追加 (HEAD5、rel240d の 5 回目の一覧の解の側。trento1 はまず HEURGAP2 (analysis/heurgap2_20261119 §3) と同じかを見る)
    "t1e": [(p, c) for p in ("trento1", "brazil3", "csched007") for c in ("ours_t1", "ourslog_t1")] + [("trento1", "highs_t1"), ("csched007", "highs_t1")],
    "t4e": [("trento1", "ourslog_t4"), ("brazil3", "ourslog_t4")],
    # 2026-12-12 追加 (HEAD5、J2UA の rel240d の一覧から。解が HiGHS より 2 倍以上悪い。HiGHS の値は一覧にあるのでログつきの ours だけ)
    "t1f": [(p, "ourslog_t1") for p in ("roi5alpha10n8", "CMS750_4", "germanrr", "sorrell3", "supportcase18", "lotsize", "neos-1456979", "tbfp-network", "neos-873061")],
    "t4f": [(p, "ourslog_t4") for p in ("roi5alpha10n8", "b1c1s1", "cvs16r128-89", "satellites2-60-fs")],
    # 2026-12-12 追加 (HEAD5、J2UA の新しい一覧から、解の側): irish-electricity (def_t1 解なし、def_t4 6.15e6、HiGHS 1T・4T 3.75e6 前後、z* 3.72e6)、
    # neos-4387871-tavua 4T (34.56、z* 33.38、highs_t4 は z* に到達)。どの部品が解を出したかを見るため HiGHS のログも取る
    "t1g": [("irish-electricity", "ourslog_t1"), ("irish-electricity", "highs_t1")],
    "t4g": [(p, c) for p in ("irish-electricity", "neos-4387871-tavua") for c in ("ourslog_t4", "highs_t4")],
}
OUT = D / "res.jsonl"
LOG = D / "logs"; LOG.mkdir(exist_ok=True)
done = {(r["problem"], r["cfg"]) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()
COMMIT = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()


def run(p, cfg):
    mps = rb.fetch(p, WT / ".miplib_cache")
    kind, th = cfg.split("_"); th = th[1:]
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS=th, ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_TRACE_INC="1", OPENBLAS_NUM_THREADS="1",
               ENOMOTO_BENCH_HIGHS_LOG="1", ENOMOTO_BENCH_SCIP_LOG="1", ENOMOTO_BENCH_SCIP_SEED="1")
    if kind == "ourslog":  # 既定に ENOMOTO_MIP_LOG=1 (ログだけ。どの部品が暫定解を出したかを見る)
        env["ENOMOTO_MIP_LOG"] = "1"
    worker = {"highs": "--worker-highs", "scip": "--worker-scip"}.get(kind, "--worker-ours")
    lf = LOG / f"{p}_{cfg}.log"
    t0 = time.time()
    with open(lf, "w") as f:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), worker, str(mps), "--time-limit", str(TL), "--threads", th],
                            cwd=WT, env=env, stdout=f, stderr=subprocess.STDOUT, text=True, timeout=TL + 300)
    lines = lf.read_text(errors="replace").splitlines()
    try: res = json.loads([l for l in lines if l.startswith("{")][-1])
    except Exception: res = {"status": "crash", "returncode": pr.returncode}  # noqa: BLE001
    tr = [[float(t), float(z)] for _, t, z in (l.split() for l in lines if l.startswith("MIP-INC ") and len(l.split()) == 3)]
    obj = res.get("objective")
    if tr and isinstance(obj, (int, float)) and abs(obj + tr[-1][1]) < abs(obj - tr[-1][1]):
        tr = [[t, -z] for t, z in tr]
    res["trace"] = tr
    r = {"problem": p, "cfg": cfg, "seed": 1, "tl": TL, "result": res, "wall": round(time.time() - t0, 1), "commit": COMMIT, "at": time.strftime("%m-%d %H:%M:%S")}
    with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
    print(p, cfg, res.get("status"), res.get("objective"), flush=True)


todo = [j for j in JOBS[sys.argv[1]] if j not in done]
for p in dict.fromkeys(p for p, _ in todo):  # 並べて回す前に 1 本ずつ取っておく (同じ問題を 2 本で同時に取ると片方が落ちた)
    rb.fetch(p, WT / ".miplib_cache")
with ThreadPoolExecutor(int(sys.argv[2]) if len(sys.argv) > 2 else 1) as ex:
    list(ex.map(lambda j: run(*j), todo))
