"""G1 の値を 1 つずつ端 (いつも片方の道) に振った腕。python3 g1_arms.py path > g1_path.txt で道筋を 12 問で比べ、g1_arms.py ir > jobs_g1ir.json で命令数の仕事を作る"""
import json, sys, os, subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[2]
A = {"def": {}}
def ends(n, var, off, on): A[n + "0"] = {var: off}; A[n + "1"] = {var: on}
ends("uab", "ENOMOTO_T_U_HYPER_ABORT", "0", "1")          # 1: 打ち切らない
ends("uhc", "ENOMOTO_FTRAN_U_HYPER", "0", "2")            # 0: 超疎を使わない、2: いつも試す
ends("uht", "ENOMOTO_FTRAN_U_HYPER_TAU", "0", "2")
ends("bth", "ENOMOTO_T_BTRAN_HYPER_FRACTION", "0", "2")
ends("bls", "ENOMOTO_BTRAN_L_SCATTER", "0", "1")          # 0: いつも集める、1: いつも散らす
ends("pli", "ENOMOTO_T_PRICE_LIST_DENSITY", "-1", "1")    # -1: いつも全行、1: いつも一覧
ends("pde", "ENOMOTO_T_PRICE_DENSE_RESULT", "0", "1e-12") # 0: 密結果にしない、1e-12: いつも密結果
ends("xbl", "ENOMOTO_T_XB_LIST_DENSITY", "-1", "9")
ends("exd", "ENOMOTO_EXPECTED_DENSITY_GATE", "1", "0")    # 1: 予測の門なし、0: いつも密
ends("spm", "ENOMOTO_T_SPARSE_PATH_MIN_M", "100000000", "0")
A["chm0"] = {"ENOMOTO_T_CHUZR_HEAP_ADAPTIVE_MIN_M": "1"}  # 行数の境なし (疎経路の境 300 は残る)
ends("chr", "ENOMOTO_T_CHUZR_HEAP_ADAPTIVE_RATIO", "1e18", "0")  # 1e18: いつも走査、0: いつもヒープ
ends("deta", "ENOMOTO_T_DENSE_ETA_FRACTION", "1", "0")    # 1: 密 eta を作らない
ends("tgp", "ENOMOTO_T_TAU_GP_FRACTION", "0", "1")
A["drh0"] = {"ENOMOTO_T_DENSE_RHS_FRACTION": "1"}         # 右辺の門なし
# 命令数のふるいの腕 (道筋が 12 問で同じだったものと、その組み合わせ)
A["uhg1"] = {**A["uhc1"], **A["uht1"]}; A["uhg1a"] = {**A["uhg1"], **A["uab1"]}; A["uhg0"] = {**A["uhc0"], **A["uht0"]}  # 超疎の U 段: いつも試す / 打ち切りもなし / 使わない
A["m01"] = {"ENOMOTO_T_U_HYPER_ABORT": "0.1"}  # 打ち切りを密度の門と同じ値に
NL = {"ran14x18-disj-8": 400, "neos-1456979": 100, "neos-860300": 100, "neos-911970": 1000, "roll3000": 400, "qiu": 500, "noswot": 2000, "binkar10_1": 800}
P = ["neos-860300", "ran14x18-disj-8", "neos-911970", "dcmulti", "30n20b8", "roll3000", "binkar10_1", "rout", "qiu", "mzzv42z", "noswot", "neos-1456979"]
def run(a):
    p, n = a
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(W / "python"), ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_DYNCOUNT="lp", **A[n], **({"ENOMOTO_MIP_NODE_LIMIT": str(NL[p])} if p in NL else {}))
    r = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(W / f".miplib_cache/{p}.mps"), "--time-limit", "300", "--threads", "1"], env=env, capture_output=True, text=True, cwd="/")
    o = next((json.loads(l) for l in reversed(r.stdout.strip().splitlines()) if l.startswith("{")), {}); d = next((json.loads(l[9:]) for l in r.stderr.splitlines() if l.startswith("DYNCOUNT {")), {})
    return p, n, (o.get("nodes"), d.get("lp_iters"), o.get("objective"), o.get("bound")), o.get("time") or 0
if __name__ == "__main__":
    if sys.argv[1] == "path":
        R = {}
        with ThreadPoolExecutor(4) as x:
            for p, n, k, t in x.map(run, [(p, n) for n in A for p in P]): R[p, n] = (k, t)
        for n in A:
            bad = [f"{p}({R[p, n][0][0]}/{R[p, n][0][1]})" for p in P if R[p, n][0] != R[p, "def"][0]]
            print(n, f"秒の合計 {sum(R[p, n][1] for p in P):.0f}", "道筋が違う", len(bad), *bad, flush=True)
    else:
        sel = sys.argv[2].split(",") if len(sys.argv) > 2 else list(A)
        NL.update({"neos-860300": 30, "ran14x18-disj-8": 130, "roll3000": 130, "neos-1456979": 30})  # ふるいは短く
        P = [p for p in P if p not in ("30n20b8", "mzzv42z")]  # 長いので最後の確かめだけ
        print(json.dumps([[p, 1, 300, n, 1, {**A[n], **({"ENOMOTO_MIP_NODE_LIMIT": str(NL[p])} if p in NL else {})}] for p in P for n in sel]))
