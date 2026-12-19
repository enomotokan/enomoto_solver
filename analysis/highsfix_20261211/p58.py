"""HIGHSFIX の直しで P58 の速さが変わらないかの計測: python analysis/highsfix_20261211/p58.py <名前> <スレッド> <種,...> <秒> <設定,...> <問題,...>
腕 new (既定 = 直しの入った版) と old (同じ版で直しをすべて `ENOMOTO_T_…=0` で切る = 直しの前の動き)。同じ版・同じ台で (問題, 種) ごとに続けて解く。
解き方は analysis/lcgtree_20261209/run.py と同じ (scripts/run_miplib_benchmark.py --worker-ours、ENOMOTO_T_MIP_SEED)。結果は res_<名前>.jsonl。"""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
OLD = {k: "0" for k in ["ENOMOTO_T_FORCING_MOVE", "ENOMOTO_T_DOUBLETON_TERM_RANGE", "ENOMOTO_T_OPPOSITE_PAIR_ABS", "ENOMOTO_T_DUALEQ_ABS",
                          "ENOMOTO_T_ROWSINGLETON_NARROW_KEEP", "ENOMOTO_T_ROWSINGLETON_PRECISION", "ENOMOTO_T_DUALFIX_COST_RANGE",
                          "ENOMOTO_T_PATH_BASE_TERM_RANGE", "ENOMOTO_T_FORCEQ_NEGLIGIBLE", "ENOMOTO_T_PROP_ROUND_RELAX"]}
# prev: 2 組目の直し (DOMCOL・受け入れ時の研磨・元の問題での確かめ・整数の LP 解のノードの分枝) だけを切る (1 組目の push の状態)
PREV = {k: "0" for k in ["ENOMOTO_T_DOMCOL_WORST_ABS", "ENOMOTO_T_POLISH_NEED", "ENOMOTO_T_MIP_ORIGCHK", "ENOMOTO_T_MIP_INTNODE_BRANCH"]}
CFGS = {"new": {}, "old": OLD, "prev": PREV}
name, th, tl = sys.argv[1], sys.argv[2], float(sys.argv[4])
seeds = [int(s) for s in sys.argv[3].split(",")]
cfgs = sys.argv[5].split(",")
probs = sys.argv[6].split(",")
OUT = D / f"res_{name}.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l); done.add((r["problem"], r["cfg"], r["seed"]))
for i, p in enumerate(probs):
    mps = rb.fetch(p, WT / ".miplib_cache")
    for seed in seeds:
        order = cfgs[(i + seed) % len(cfgs):] + cfgs[:(i + seed) % len(cfgs)]
        for c in order:
            if (p, c, seed) in done: continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(CFGS[c]); env["ENOMOTO_MIP_THREADS"] = th; env["ENOMOTO_T_MIP_SEED"] = str(seed)
            # 研磨・元の問題での確かめの集計の行を出す (表示だけ。どの腕にも付ける)。計測の台の決まり: OpenBLAS の待ちのスレッドを止める
            env["ENOMOTO_MIP_POLISH_STATS"] = "1"; env["OPENBLAS_NUM_THREADS"] = "1"
            t0 = time.time()
            with tempfile.TemporaryFile("w+") as ef:
                try:
                    pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", th],
                                        cwd=WT, env=env, stdout=subprocess.PIPE, stderr=ef, text=True, timeout=tl + 300)
                    out = pr.stdout
                except subprocess.TimeoutExpired:
                    out = ""
                ef.seek(0)
                lt, lth = [], []
                for l in ef:
                    if l.startswith("LCGTREE: "):
                        try: lt.append(json.loads(l[9:]))
                        except Exception: pass  # noqa: BLE001
                    elif l.startswith("MIP: ORIGCHK:") or l.startswith("MIP: POLISH_STRICT=2:"):
                        lth.append(l.strip())
                    elif l.startswith("LCGTHREAD: "):
                        try: lth.append(json.loads(l[11:]))
                        except Exception: pass  # noqa: BLE001
            try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
            except Exception: res = {"status": "crash"}  # noqa: BLE001
            with open(OUT, "a") as f:
                f.write(json.dumps({"problem": p, "th": th, "cfg": c, "seed": seed, "tl": tl, "status": res.get("status"), "time": res.get("time"), "nodes": res.get("nodes"),
                                    "obj": res.get("objective"), "bound": res.get("bound"), "wall": round(time.time() - t0, 2), "stats": [x for x in lth if isinstance(x, str)] }) + "\n")
