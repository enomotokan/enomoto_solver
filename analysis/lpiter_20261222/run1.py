"""lpiter (2026-12-22) のノードの LP の計測 (analysis/lpwarm_20261211/run1.py の写し、スレッドは RUN1_THREADS、種は RUN1_SEED)。
1 問を 4 スレッド・TL 秒で解き、結果と stderr の `MIP: nodelp` の行を <出力>.jsonl に 1 行で書く (stderr 全体は logs/<問題>_<設定>_<rep>.log)。
使い方: python run1.py 出力.jsonl 設定 問題 秒 rep
設定は CFGS の名前 (diag: 既定 + 計数 ENOMOTO_MIP_NODELP_DIAG、plain: 環境変数なし、ほかは試作 + 計数)。
"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
DG = {"ENOMOTO_MIP_NODELP_DIAG": "1"}
CFGS = {
    "plain": {},
    "diag": dict(DG),
    # 試作 ENOMOTO_SIMPLEX_BFRT_GROUP (双対の比のテストを HiGHS 流の組ごとの BFRT に、自由列は |alpha| 最大で選ぶ)
    "gz": {"ENOMOTO_SIMPLEX_BFRT_GROUP": "gz"},
    "gzdiag": dict(DG, ENOMOTO_SIMPLEX_BFRT_GROUP="gz"),
    # 試作 ENOMOTO_MIP_NODELP_BFRT_GROUP (木のノードの LP だけ gz)
    "nbg": {"ENOMOTO_MIP_NODELP_BFRT_GROUP": "1"},
    "nbgdiag": dict(DG, ENOMOTO_MIP_NODELP_BFRT_GROUP="1"),
    # 試作 ENOMOTO_MIP_NODELP_BFRT_GROUP=h (lpwarm_20261211: ノードの LP が重いスレッドだけ gz、入れたら戻さない)
    "nbgh": {"ENOMOTO_MIP_NODELP_BFRT_GROUP": "h"},
    # 試作 ENOMOTO_MIP_NODELP_BFRT_GROUP=c (段なし: 既定と gz を手間の移動平均で選ぶ)
    "nbgc": {"ENOMOTO_MIP_NODELP_BFRT_GROUP": "c"},
}
for k, v in list(os.environ.items()):
    # 追加の設定: NODELP_CFG_<名前>="K=V,K=V"
    if k.startswith("NODELP_CFG_"):
        CFGS[k[len("NODELP_CFG_"):].lower()] = dict(DG, **dict(x.split("=", 1) for x in v.split(",")))
out, cfg, p, tl, rep = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
mps = rb.fetch(p, WT / ".miplib_cache")
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
thr = os.environ.get("RUN1_THREADS", "4")
env.update(ENOMOTO_MIP_THREADS=thr, **CFGS[cfg])
if os.environ.get("RUN1_SEED"):
    env["ENOMOTO_T_MIP_SEED"] = os.environ["RUN1_SEED"]  # 種を rep と別に与える (7 問の 3 回ずつ: rep = 種 x 10 + 回)
elif rep > 0:
    env["ENOMOTO_T_MIP_SEED"] = str(rep)  # rep > 0 は種 (rep 0 は種なし = 既定)
# 機械 (2026-12-12 のコンテナ再起動で 2.30GHz から 2.10GHz に変わったので、以後の行に書く)
try:
    CPU = next(l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name"))
except Exception:  # noqa: BLE001
    CPU = "?"
t0 = time.time()
(D / "logs").mkdir(exist_ok=True)
try:
    r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", thr],
                       cwd=WT, env=env, capture_output=True, text=True, timeout=tl * 2 + 300)
    res = json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1])
    err = r.stderr
except Exception as e:  # noqa: BLE001
    res = {"status": "crash", "error": str(e)[:300]}
    err = ""
(D / "logs" / f"{p}_{cfg}_{rep}.log").write_text(err)
nl = [l for l in err.splitlines() if l.startswith("MIP: nodelp")]
with open(out, "a") as f:
    f.write(json.dumps({"problem": p, "cfg": cfg, "rep": rep, "tl": tl, "wall": round(time.time() - t0, 1), "result": res, "nodelp": nl, "cpu": CPU}) + "\n")
print(p, cfg, rep, res.get("status"), round(res.get("time") or 0, 1), res.get("nodes"), res.get("objective"), res.get("bound"), flush=True)
