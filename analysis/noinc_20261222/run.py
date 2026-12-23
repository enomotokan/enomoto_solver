"""noinc の計測: python3 run.py 問題,... → res.jsonl (続きから)。600 秒で暫定解のない問題を、HiGHS 1.16.1 (highspy) 1T 1 回と、
当方 (印なしの既定) 1T 種 1〜3・4T 種 1 で、問題ごとに同じ台で続けて回す。OPENBLAS_NUM_THREADS=1。drop_caches はしない。
当方は ENOMOTO_MIP_LOG=1 の標準エラー全体、HiGHS はログ全体を logs/<問題>_<解き手>_t<スレッド>_s<種>.log.gz に残す (解探しの呼び出しを追うため)。
計測中の印 <git dir>/measuring を置く (build_checked・push_checked が見る)。"""
import atexit, gzip, json, os, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
PROBS = sys.argv[1].split(","); OUT = D / os.environ.get("NOINC_RES", "res.jsonl"); TL = 600
JOBS = [("highs", 1, 1), ("ours", 1, 1), ("ours", 1, 2), ("ours", 1, 3), ("ours", 4, 1)]
# 診断の腕 (HEAD5 の参考、2026-12-21): 試作 ENOMOTO_MIP_FJLCG1T=gp (GZRx、analysis/structheur_20261218) を入れた当方 1T 種 1。
# python3 run.py 問題,... fjlcg で、この腕だけを回す
# 診断の腕 plunge (HEAD5 の依頼、2026-12-21、コードは変えない): 1 回の潜りのノード数の上限と潜りの深さの通算の上限を大きくし、
# 潜りが葉まで届くかを見る。HGS_PLUNGE_NODES は兄弟へ戻る判断 (solver.rs 21781) にも効くので、HiGHS の形 (潜りは葉まで、100 は兄弟へ戻る判断だけ) とは違う。
# python3 run.py 問題,... plunge で 1T 種 1〜3 を回す
ARMS = {"ours": {}, "fjlcg": {"ENOMOTO_MIP_FJLCG1T": "gp"},
        "plunge": {"ENOMOTO_T_MIP_HGS_PLUNGE_NODES": "10000", "ENOMOTO_T_MIP_PLUNGE_DEPTH_MAX": "10000"}}
if len(sys.argv) > 2 and sys.argv[2] == "fjlcg":
    JOBS = [("fjlcg", 1, 1)]
# 診断の腕 subv (HEAD5 の依頼、2026-12-21、コードは変えない): ENOMOTO_MIP_SUBMIP_VERBOSE=1 でサブ MIP の経過の行も出し、
# 根のサブ MIP の潜りが葉に届くか (ノード数・open・葉) を読む。python3 run.py 問題,... subv で 1T 種 1
ARMS["subv"] = {"ENOMOTO_MIP_SUBMIP_VERBOSE": "1"}
if len(sys.argv) > 2 and sys.argv[2] == "subv":
    JOBS = [("subv", 1, 1)]
# 診断の腕 rootsub (コードは変えない): 既存の試作 ENOMOTO_MIP_T1ROOTSUB=1 (1T の外側の根のサブ MIP の手間の期限を (元の上限 - 経過) まで延ばす。
# 根のヒューリスティクスの 1 本の上限 ROOTCAP h があればそこまで)。根のサブ MIP が 6 秒の期限で 0 ノードのまま止まる型 (worse_primal_20261211 の型 A) か
# を見る。python3 run.py 問題,... rootsub で 1T 種 1
ARMS["rootsub"] = {"ENOMOTO_MIP_T1ROOTSUB": "1"}
if len(sys.argv) > 2 and sys.argv[2] == "rootsub":
    JOBS = [("rootsub", 1, 1)]
# 診断の腕 crnd (コードは変えない): centralrnd_20261212 の B の組 (内点からの丸めの門を外し、費用 0 の内点、丸めの猶予)。
# irish-electricity の根で HiGHS の central rounding (C) に当たる手が回るか。python3 run.py 問題,... crnd で 1T 種 1
ARMS["crnd"] = {"ENOMOTO_MIP_CENTRALRND": "gl", "ENOMOTO_MIP_IPMRND_GRACE": "1", "ENOMOTO_T_MIP_IPM_MODE": "1"}
# crnd2 (HEAD5 の依頼 irish の調べ、コードは変えない): crnd に、内点からの丸めの予算の割合 ENOMOTO_T_MIP_IPM_TIME_FRAC を 0.05 → 0.2 に広げたもの
# (内点法が 30 s の手間の予算を使い切り、丸めが 2 点で止まっているかを見る。値は診断用)
ARMS["crnd2"] = dict(ARMS["crnd"], ENOMOTO_T_MIP_IPM_TIME_FRAC="0.2")
if len(sys.argv) > 2 and sys.argv[2] == "crnd2":
    JOBS = [("crnd2", 1, 1)]
if len(sys.argv) > 2 and sys.argv[2] == "crnd":
    JOBS = [("crnd", 1, 1)]
# 診断の腕 dump (コードは変えない): ENOMOTO_MIP_DIAG_SUBMIPDUMP で外側の求解のサブ MIP を固定を入れた境界のまま dump/<問題>/sub<番号>.mps に書く。
# 同じ部分問題を HiGHS と当方の外側の求解で解き比べ、固定の選び方とサブ MIP を解く力を分ける (hsfast.md 8 節と同じ)。1T 種 1
if len(sys.argv) > 2 and sys.argv[2] == "dump":
    JOBS = [("dump", 1, 1)]
    ARMS["dump"] = {}
# 診断の腕 subcut・subcutrs (コードは変えない): 既定の ENOMOTO_MIP_SUBMIP_HIGHS (-s) から c を外し (-sc)、サブ MIP の根のカットを
# 親と同じ 25 ラウンド・停滞 10 回から、サブ MIP 用の上限 (ENOMOTO_T_MIP_SUBMIP_CUT_ROUNDS 5) に戻す。HiGHS 1.16.1 はサブ MIP の根のカットを
# 5 ラウンドまで (HighsMipSolverData.cpp 2204、停滞 3 回)。subcutrs はさらに T1ROOTSUB=1 (根のサブ MIP の期限を延ばす) を重ねる。1T 種 1
ARMS["subcut"] = {"ENOMOTO_MIP_SUBMIP_HIGHS": "-sc"}
ARMS["subcutrs"] = {"ENOMOTO_MIP_SUBMIP_HIGHS": "-sc", "ENOMOTO_MIP_T1ROOTSUB": "1"}
if len(sys.argv) > 2 and sys.argv[2] in ("subcut", "subcutrs"):
    JOBS = [(sys.argv[2], 1, 1)]
# 比べ subcmp (HEAD5 の依頼): サブ MIP が効く問題で subcut が弱くならないか。既定 (ours) と subcut を 1T 種 1〜3 で同じ台に並べる
if len(sys.argv) > 2 and sys.argv[2] == "subcmp":
    JOBS = [(a, 1, s) for s in (1, 2, 3) for a in ("ours", "subcut")]
# 診断の腕 subfj (コードは変えない): 既存の試作 ENOMOTO_MIP_SUBFJ=1 (外側の求解のサブ MIP の前に、固定した境界のまま FJ + Local-MIP を回す、
# slow_coll_20261219/hsfast.md 8.3 節)。germanrr の根の被約費用のサブ問題は、外側の求解の PRECHAIN L (FJ + Local-MIP) だけが解を出していた。1T 種 1〜3
ARMS["subfj"] = {"ENOMOTO_MIP_SUBFJ": "1"}
if len(sys.argv) > 2 and sys.argv[2] == "subfj":
    JOBS = [("subfj", 1, s) for s in (1, 2, 3)]
# subfjcmp (HEAD5 の依頼): hsfast 8.3 で SUBFJ が悪くした問題で、既定 (ours) と subfj を 1T 種 1〜3 で同じ台に並べる。
# subfjcut: SUBFJ と subcut (-sc) を両方入れた腕 (A1 と A2 が重なる問題向け)。1T 種 1〜3
ARMS["subfjcut"] = {"ENOMOTO_MIP_SUBFJ": "1", "ENOMOTO_MIP_SUBMIP_HIGHS": "-sc"}
if len(sys.argv) > 2 and sys.argv[2] == "subfjcmp":
    JOBS = [(a, 1, s) for s in (1, 2, 3) for a in ("ours", "subfj")]
if len(sys.argv) > 2 and sys.argv[2] == "subfjcut":
    JOBS = [("subfjcut", 1, s) for s in (1, 2, 3)]
# 診断の腕 nestv・nestwide (HEAD5 の依頼「入れ子のサブ MIP の枠」、コードは変えない。1T 種 1)
# nestv: subcut (-sc) に SUBMIP_VERBOSE を足し、サブ MIP の中の RENS (入れ子) の枠と終わり方を見る
# nestwide: nestv に、入れ子の RENS の枠を既存のつまみで広げたもの (ノード上限の倍率 0.1 → 1、時間は残りの 15%・最大 3 秒 → 残り全部)。
# 値は診断のためだけのもの (直し方の案ではない)
ARMS["nestv"] = {"ENOMOTO_MIP_SUBMIP_HIGHS": "-sc", "ENOMOTO_MIP_SUBMIP_VERBOSE": "1"}
ARMS["nestwide"] = {"ENOMOTO_MIP_SUBMIP_HIGHS": "-sc", "ENOMOTO_MIP_SUBMIP_VERBOSE": "1", "ENOMOTO_T_MIP_SUBMIP_RENS_NODES_MULT": "1",
                    "ENOMOTO_T_MIP_SUBMIP_RENS_TIME_FRAC": "1", "ENOMOTO_T_MIP_SUBMIP_RENS_TIME_MAX": "1e9"}
# nestwide0: nestwide から -sc (subcut) を外したもの (入れ子の RENS の枠だけで効くか)
ARMS["nestwide0"] = {"ENOMOTO_MIP_SUBMIP_VERBOSE": "1", "ENOMOTO_T_MIP_SUBMIP_RENS_NODES_MULT": "1",
                     "ENOMOTO_T_MIP_SUBMIP_RENS_TIME_FRAC": "1", "ENOMOTO_T_MIP_SUBMIP_RENS_TIME_MAX": "1e9"}
# nw_noN・nw_noF・nw_noM (HEAD5 の依頼): nestwide から枠を 1 つずつ既定に戻し、3 つの枠 (ノード 0.1・時間 0.15・最大 3 s) のどれが効いているかを分ける
_W = ARMS["nestwide"]
ARMS["nw_noN"] = {k: v for k, v in _W.items() if k != "ENOMOTO_T_MIP_SUBMIP_RENS_NODES_MULT"}
ARMS["nw_noF"] = {k: v for k, v in _W.items() if k != "ENOMOTO_T_MIP_SUBMIP_RENS_TIME_FRAC"}
ARMS["nw_noM"] = {k: v for k, v in _W.items() if k != "ENOMOTO_T_MIP_SUBMIP_RENS_TIME_MAX"}
if len(sys.argv) > 2 and sys.argv[2] in ("nestv", "nestwide", "nestwide0", "nw_noN", "nw_noF", "nw_noM"):
    seeds = [int(x) for x in sys.argv[3].split(",")] if len(sys.argv) > 3 else [1]
    JOBS = [(sys.argv[2], 1, s) for s in seeds]
# nestcmp (別の台で分けて回す): 既定 (ours)・nestwide0・nestwide を 1T 種 1〜3 で同じ台に並べる
# nestabl (同): cmflsp50 種 1 で、既定・nestwide と、枠を 1 つずつ既定に戻す nw_noN・nw_noF・nw_noM を同じ台に並べる
if len(sys.argv) > 2 and sys.argv[2] == "nestcmp":
    JOBS = [(a, 1, s) for s in (1, 2, 3) for a in ("ours", "nestwide0", "nestwide")]
if len(sys.argv) > 2 and sys.argv[2] == "nestabl":
    JOBS = [(a, 1, 1) for a in ("ours", "nestwide", "nw_noN", "nw_noF", "nw_noM")]
# nestmin (HEAD5 の依頼、2026-12-22): いちばん小さい直しの形。nestabl で効いていたのは入れ子の RENS のノード上限の倍率だけだったので、
# -sc とノード上限の倍率 1 だけを入れ、時間の 2 つの枠 (TIME_FRAC・TIME_MAX) は既定のまま。VERBOSE は付けない。
# python3 run.py 問題,... nestmin 種,... で、既定 (ours)・nestmin・nestwide (参考) を 1T で同じ台に並べる
ARMS["nestmin"] = {"ENOMOTO_MIP_SUBMIP_HIGHS": "-sc", "ENOMOTO_T_MIP_SUBMIP_RENS_NODES_MULT": "1"}
if len(sys.argv) > 2 and sys.argv[2] == "nestmin":
    seeds = [int(x) for x in sys.argv[3].split(",")] if len(sys.argv) > 3 else [1]
    JOBS = [(a, 1, s) for s in seeds for a in ("ours", "nestmin", "nestwide")]
# nestdeep (HEAD5 の依頼、2026-12-22): nestmin では cmflsp50 が解けなかった (時間の枠も要る)。10teams の損と rout の得は外側の -sc から来る (FKBv) ので、
# -sc を入れ子だけに限り (SUBMIP_HIGHS_DEEP=-c)、時間の枠を片方ずつ・両方広げる。n_fm は -sc なしで枠だけ広げたもの。VERBOSE は付けない。
# python3 run.py 問題 nestdeep 種,... で d_f・d_m・d_fm・n_fm を 1T で同じ台に並べる
_N = {"ENOMOTO_T_MIP_SUBMIP_RENS_NODES_MULT": "1"}; _F = {"ENOMOTO_T_MIP_SUBMIP_RENS_TIME_FRAC": "1"}; _M = {"ENOMOTO_T_MIP_SUBMIP_RENS_TIME_MAX": "1e9"}
_DC = {"ENOMOTO_MIP_SUBMIP_HIGHS_DEEP": "-c"}
ARMS["d_f"] = {**_DC, **_N, **_F}; ARMS["d_m"] = {**_DC, **_N, **_M}; ARMS["d_fm"] = {**_DC, **_N, **_F, **_M}; ARMS["n_fm"] = {**_N, **_F, **_M}
# nw_q: nestwide から VERBOSE だけを外したもの (nestdeep の d_fm・n_fm がどちらも 2/5 で nestwide の 5/5 に届かなかったので、外側の -sc が要るのか、
# VERBOSE が道筋を変えているのかを分ける)。python3 run.py 問題 nw_q 種,...
ARMS["nw_q"] = {"ENOMOTO_MIP_SUBMIP_HIGHS": "-sc", **_N, **_F, **_M}
if len(sys.argv) > 2 and sys.argv[2] == "nw_q":
    JOBS = [("nw_q", 1, int(x)) for x in sys.argv[3].split(",")]
if len(sys.argv) > 2 and sys.argv[2] == "nestdeep":
    seeds = [int(x) for x in sys.argv[3].split(",")] if len(sys.argv) > 3 else [1]
    JOBS = [(a, 1, s) for s in seeds for a in ("d_f", "d_m", "d_fm", "n_fm")]
# d_fm (FKBv の腕と同じ、コードは変えない): -sc を入れ子 (深さ 2 以上) のサブ MIP だけに限り (SUBMIP_HIGHS_DEEP=-c)、入れ子の RENS の枠を広げる。
# 外側の根のサブ MIP のカットを短くしないで cmflsp50 が直るかを見る。python3 run.py 問題 dfm 種,... で ours と d_fm を同じ台に並べる
ARMS["d_fm"] = {"ENOMOTO_MIP_SUBMIP_HIGHS_DEEP": "-c", "ENOMOTO_T_MIP_SUBMIP_RENS_NODES_MULT": "1",
                "ENOMOTO_T_MIP_SUBMIP_RENS_TIME_FRAC": "1", "ENOMOTO_T_MIP_SUBMIP_RENS_TIME_MAX": "1e9"}
if len(sys.argv) > 2 and sys.argv[2] == "dfm":
    seeds = [int(x) for x in sys.argv[3].split(",")] if len(sys.argv) > 3 else [1, 2, 3]
    JOBS = [(a, 1, s) for s in seeds for a in ("ours", "d_fm")]
if len(sys.argv) > 2 and sys.argv[2] == "plunge":
    JOBS = [("plunge", 1, 1), ("plunge", 1, 2), ("plunge", 1, 3)]
LOGS = D / os.environ.get("NOINC_LOGS", "logs"); LOGS.mkdir(parents=True, exist_ok=True)
done = {(r["problem"], r["solver"], r["threads"], r["seed"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
SRC = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
# NOINC_SRC: 拡張を前の版のまま使うとき (先端を取り込んだ後にビルドし直していないとき) の版の記録
SRC = os.environ.get("NOINC_SRC", SRC)
GITDIR = Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARK = GITDIR / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat noinc 計測\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
def _unmark(*_):
    try:
        if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
    except OSError: pass
atexit.register(_unmark); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0["OPENBLAS_NUM_THREADS"] = "1"
for p in PROBS:
    mps = rb.fetch(p, WT / ".miplib_cache")
    for solver, th, seed in JOBS:
        if (p, solver, th, seed) in done: continue
        env = dict(env0)
        if solver in ARMS:
            env["ENOMOTO_MIP_LOG"] = "1"; env["ENOMOTO_T_MIP_SEED"] = str(seed); env.update(ARMS[solver])
            if solver == "dump":
                (D / "dump" / p).mkdir(parents=True, exist_ok=True); env["ENOMOTO_MIP_DIAG_SUBMIPDUMP"] = str(D / "dump" / p)
        else:
            env["ENOMOTO_BENCH_HIGHS_LOG"] = "1"
        t0 = time.time()
        try:
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), f"--worker-{'highs' if solver == 'highs' else 'ours'}", str(mps), "--time-limit", str(TL), "--threads", str(th)],
                                env=env, capture_output=True, text=True, timeout=TL + 600)
            out, errs, rc = pr.stdout, pr.stderr, pr.returncode
        except subprocess.TimeoutExpired as e:
            out = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or ""); errs = e.stderr.decode() if isinstance(e.stderr, bytes) else (e.stderr or ""); rc = "timeout"
        res = None
        for l in reversed(out.strip().splitlines()):
            if l.startswith("{"):
                try: res = json.loads(l); break
                except Exception: pass  # noqa: BLE001
        if res is None: res = {"status": "crash", "rc": rc}
        with gzip.open(LOGS / f"{p}_{solver}_t{th}_s{seed}.log.gz", "wt") as f: f.write(out + "\n" + errs)
        with open(OUT, "a") as f:
            f.write(json.dumps({"problem": p, "solver": solver, "threads": th, "seed": seed, "tl": TL, "src": SRC, "result": res, "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
        print(p, solver, th, seed, res.get("status"), res.get("objective"), res.get("time"), flush=True)
