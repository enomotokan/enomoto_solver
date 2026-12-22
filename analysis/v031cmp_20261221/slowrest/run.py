"""v031cmp で tip が遅くなった未調査の問題 (slowrest.md) の切り分け (HEAD5 2026-12-22)。リポジトリの根から:
    python3 analysis/v031cmp_20261221/slowrest/run.py ab                 # 手順 1: v031 と tip を種 1〜5 で → res_ab.jsonl
    python3 analysis/v031cmp_20261221/slowrest/run.py arms 問題:T [...]  # 手順 2: tip の 9 腕 (slow7 の 8 腕 + LCGBANK_FIX=ac) → res_arms.jsonl
      (種は環境変数 SEEDS=1,2,3 で変える。既定は 1,2。ab は PROBS=問題:T,... で問題を絞れる)
- 作業木: ../es_v031 = c515cc5d5a (0.3.1、main)、../es_tip = 938a27741c (2026-12-22 の先端)。どちらも cargo build --release の .so を
  python/enomoto_solver/ に写したもの (setup.sh と同じ形、pip install -e はしない)。PYTHONPATH=<作業木>/python で読む。
- 解き方・環境は slow7/run7.py と同じ (ハーネス --worker-ours、ENOMOTO_ を外して種・スレッドだけ置き、腕の変数を足す)。600 秒、OPENBLAS_NUM_THREADS=1。
- 同じ (問題, 種) の腕は続けて解き、腕の順は (問題, 種) ごとに入れ替える。
- 止めても同じコマンドで続きから回る (crash・killed はやり直す)。計測中の印を置く。drop_caches は使わない。"""
import json, os, socket, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
ROOT = D.parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
WT = {"v031": Path(os.environ.get("WT_V031") or ROOT.parent / "es_v031"), "tip": Path(os.environ.get("WT_TIP") or ROOT.parent / "es_tip")}
VER = {"v031": "c515cc5d5a", "tip": "938a27741c"}
if sys.argv[1] == "ro":  # analysis/closedgap_20261222 7 節: 返す目的値を c^T x に (7e463379b) を ../es_rawobj で、既定と RAWOBJ=0 で比べる
    WT = {"ro": Path(os.environ.get("WT_RO") or ROOT.parent / "es_rawobj")}
    VER = {"ro": "7e463379b"}
elif sys.argv[1] == "cg":  # analysis/closedgap_20261222: 刻みの直し (331c8294c) を ../es_cg で、既定 (直し入) と ENOMOTO_MIP_TINYSTEP=0 (前の形) で比べる
    WT = {"cg": Path(os.environ.get("WT_CG") or ROOT.parent / "es_cg")}
    VER = {"cg": "331c8294c"}
elif sys.argv[1] == "diag":  # 使い道の切り分け (診断 ENOMOTO_MIP_DIAG_CLQTAB_USE、7c76a0406) は ../es_diag だけで解く
    WT = {"diag": Path(os.environ.get("WT_DIAG") or ROOT.parent / "es_diag")}
    VER = {"diag": "7c76a0406"}
TL = 600
# 手順 1 の問題とスレッド数 (v031cmp の種 1 で (秒+10) の比が 1.15 を超えた未調査のもの)
P1 = ["swath2", "pk1", "eil33-2", "qiu", "mine-90-10"]
P4 = ["noswot", "physiciansched6-2", "30n20b8", "neos-480878", "ran14x18-disj-8", "nw04", "opt1217", "nu25-pr12",
      "maritime-jg3d9", "neos-859770", "eil33-2", "neos-831188", "mas74", "mkc1"]
# 手順 2 の腕: slow7 の 8 腕 (12-20〜21 に既定にしたものを 1 つずつ前の値に戻す) + LCGBANK_FIX=ac。どれも tip の作業木で解く
ARMS9 = {
    "base": {},
    "treerows0": {"ENOMOTO_MIP_TREEROWS": "0"},
    "depdrop_s_orb0": {"ENOMOTO_MIP_DEPDROP": "s", "ENOMOTO_MIP_SYM_OF_ORBIT_AUTO": "0"},
    "dualeqcs0": {"ENOMOTO_MIP_DUALEQ_CS": "0"},
    "subcomp0": {"ENOMOTO_MIP_SUBCOMP": "0"},
    "objpropredo0": {"ENOMOTO_MIP_OBJPROP_REDO": "0"},
    "objclq0_sms0": {"ENOMOTO_MIP_OBJCLQ": "0", "ENOMOTO_MIP_SMSRESTART": "0"},
    "inffirst_p": {"ENOMOTO_MIP_PRE1T_INFFIRST": "p"},
    "lcgb_ac": {"ENOMOTO_MIP_LCGBANK_FIX": "ac"},
    # 先端 938a27741c は cfg.TIP de6edc1eb6 より後に次の 2 つも既定にしたので、それも戻す腕を足す
    "clqtab0": {"ENOMOTO_MIP_CLQTAB": "0"},
    "halt0": {"ENOMOTO_MIP_LCGHALT": "0", "ENOMOTO_MIP_BGHALT_PROVED": "0"},
    # 2 つを組にした腕を分けるための腕 (ARMS=... で選ぶ。ARMS を付けないときの 11 腕には入れない)
    "depdrop_s": {"ENOMOTO_MIP_DEPDROP": "s"},
    "orb0": {"ENOMOTO_MIP_SYM_OF_ORBIT_AUTO": "0"},
    "objclq0": {"ENOMOTO_MIP_OBJCLQ": "0"},
    "sms0": {"ENOMOTO_MIP_SMSRESTART": "0"},
    "clqtab0_objclq0_sms0": {"ENOMOTO_MIP_CLQTAB": "0", "ENOMOTO_MIP_OBJCLQ": "0", "ENOMOTO_MIP_SMSRESTART": "0"},
    # eil33-2 4T の二分探索 (bisloop4.sh) が指した 5c71ae0f1 (CLQEXT_ROWS の既定化、12-20) を戻す腕
    "clqext0": {"ENOMOTO_MIP_CLQEXT_ROWS": "0"},
    "clqext0_clqtab0": {"ENOMOTO_MIP_CLQEXT_ROWS": "0", "ENOMOTO_MIP_CLQTAB": "0"},
}
EXTRA = ("depdrop_s", "orb0", "objclq0", "sms0", "clqtab0_objclq0_sms0", "clqext0", "clqext0_clqtab0")
MODE = sys.argv[1]
if MODE == "ab":
    PROBS = [(p, 1) for p in P1] + [(p, 4) for p in P4]
    if os.environ.get("PROBS"):  # 例 PROBS=opt1217:4,mkc1:4 (種を足して運かどうか見直すとき)
        PROBS = [(a.split(":")[0], int(a.split(":")[1])) for a in os.environ["PROBS"].split(",")]
    ARMS = {"v031": ("v031", {}), "tip": ("tip", {})}
    SEEDS = tuple(int(s) for s in os.environ.get("SEEDS", "1,2,3,4,5").split(","))
    OUT = D / "res_ab.jsonl"
elif MODE == "arms":
    PROBS = [(a.split(":")[0], int(a.split(":")[1])) for a in sys.argv[2:]]
    assert PROBS
    ARMS = {k: ("tip", v) for k, v in ARMS9.items()}
    if os.environ.get("ARMS"):
        ARMS = {k: ARMS[k] for k in os.environ["ARMS"].split(",")}
    else:
        ARMS = {k: v for k, v in ARMS.items() if k not in EXTRA}
    SEEDS = tuple(int(s) for s in os.environ.get("SEEDS", "1,2").split(","))
    OUT = D / "res_arms.jsonl"
elif MODE == "diag":
    # python3 run.py diag 問題:T ...  (ARMS で腕を選ぶ。既定は DIAG の全部、SEEDS の既定は 1,2,3,4,5) → res_diag.jsonl
    PROBS = [(a.split(":")[0], int(a.split(":")[1])) for a in sys.argv[2:]]
    assert PROBS
    X0 = {"ENOMOTO_MIP_CLQEXT_ROWS": "0"}
    U = "ENOMOTO_MIP_DIAG_CLQTAB_USE"
    DIAG = {"base": {}, "x0": X0, "x0_t0": {**X0, "ENOMOTO_MIP_CLQTAB": "0"},
            # CLQEXT_ROWS=0 で、表を 1 つの使い道だけに入れる / 1 つの使い道だけ外す
            **{f"x0_{u}": {**X0, U: u} for u in "abcd"},
            **{f"x0_no{u}": {**X0, U: "".join(c for c in "abcd" if c != u)} for u in "abcd"},
            # CLQEXT_ROWS は既定のまま
            **{f"{u}": {U: u} for u in "abcd"}, **{f"no{u}": {U: "".join(c for c in "abcd" if c != u)} for u in "abcd"},
            "t0": {"ENOMOTO_MIP_CLQTAB": "0"}, "chk_all": {U: "abcd"}, "chk_none": {U: ""}}
    ARMS = {k: ("diag", v) for k, v in DIAG.items()}
    ARMS = {k: ARMS[k] for k in os.environ["ARMS"].split(",")} if os.environ.get("ARMS") else ARMS
    SEEDS = tuple(int(s) for s in os.environ.get("SEEDS", "1,2,3,4,5").split(","))
    OUT = D / "res_diag.jsonl"
elif MODE == "cg":
    # python3 run.py cg 問題:T ...  (SEEDS の既定は 1,2,3) → analysis/closedgap_20261222/res_cg.jsonl
    PROBS = [(a.split(":")[0], int(a.split(":")[1])) for a in sys.argv[2:]]
    assert PROBS
    ARMS = {"fix": ("cg", {}), "ts0": ("cg", {"ENOMOTO_MIP_TINYSTEP": "0"})}
    ARMS = {k: ARMS[k] for k in os.environ["ARMS"].split(",")} if os.environ.get("ARMS") else ARMS
    SEEDS = tuple(int(s) for s in os.environ.get("SEEDS", "1,2,3").split(","))
    OUT = ROOT / "analysis/closedgap_20261222/res_cg.jsonl"
elif MODE == "ro":
    # python3 run.py ro 問題:T ...  (SEEDS の既定は 1、時間の上限は TLX (既定 60)) → analysis/closedgap_20261222/res_ro.jsonl
    PROBS = [(a.split(":")[0], int(a.split(":")[1])) for a in sys.argv[2:]]
    assert PROBS
    ARMS = {"ro": ("ro", {}), "ro0": ("ro", {"ENOMOTO_MIP_RAWOBJ": "0"})}
    SEEDS = tuple(int(s) for s in os.environ.get("SEEDS", "1").split(","))
    TL = float(os.environ.get("TLX", "60"))
    OUT = ROOT / "analysis/closedgap_20261222/res_ro.jsonl"
else:
    sys.exit("ab か arms か diag か cg か ro")
H = {}
for k, w in WT.items():
    H[k] = subprocess.run(["git", "-C", str(w), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    assert H[k].startswith(VER[k]), (k, H[k])
    assert subprocess.run(["git", "-C", str(w), "diff", "--quiet", "HEAD", "--", "src", "python"]).returncode == 0, f"{w} に変更がある"


def env_for(wt, extra, th, seed):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env["PYTHONPATH"] = str(WT[wt] / "python")
    env["OPENBLAS_NUM_THREADS"] = "1"
    env["ENOMOTO_T_MIP_SEED"] = str(seed)
    if th > 1: env["ENOMOTO_MIP_THREADS"] = str(th)
    env.update(extra)
    return env


for k in WT:
    p = subprocess.run([sys.executable, "-c", "import enomoto_solver as e; print(e.__file__)"], capture_output=True, text=True, env=env_for(k, {}, 1, 1), cwd="/").stdout.strip()
    assert p.startswith(str(WT[k] / "python") + "/"), (k, p)
CPU = next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), "?")
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        if r["result"].get("status") not in ("crash", "killed"): done.add((r["problem"], r["threads"], r["arm"], r["seed"]))
M = Path(subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
M.write_text(f"pid {os.getpid()}\nwhat v031cmp slowrest → {OUT.name}\n")
try:
    for seed in SEEDS:
        for i, (prob, th) in enumerate(PROBS):
            mps = rb.fetch(prob, ROOT / ".miplib_cache")
            names = list(ARMS)
            if (i + seed) % 2: names = names[::-1]
            for arm in names:
                if (prob, th, arm, seed) in done: continue
                wt, extra = ARMS[arm]
                t0 = time.time()
                with tempfile.TemporaryFile("w+") as ef:
                    try:
                        pr = subprocess.run([sys.executable, str(ROOT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", str(th)],
                                            cwd="/", env=env_for(wt, extra, th, seed), stdout=subprocess.PIPE, stderr=ef, text=True, timeout=TL + 300)
                        out, rc = pr.stdout, pr.returncode
                    except subprocess.TimeoutExpired:
                        out, rc = "", "killed"
                try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
                except Exception: res = {"status": "killed" if rc == "killed" else "crash", "returncode": rc}  # noqa: BLE001
                res.pop("trace", None)
                with open(OUT, "a") as f:
                    f.write(json.dumps({"problem": prob, "arm": arm, "threads": th, "seed": seed, "tl": TL, "env": extra, "result": res,
                                        "wall": round(time.time() - t0, 1), "commit": H[wt], "host": socket.gethostname(), "cpu": CPU, "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
                print(prob, th, arm, seed, res.get("status"), res.get("objective"), round(res.get("time") or 0, 1), res.get("nodes"), flush=True)
finally:
    if M.exists() and M.read_text().startswith(f"pid {os.getpid()}\n"): M.unlink()
print("all-done")
