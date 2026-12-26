"""bab6 の同じ LP で、当方の札と HiGHS の種・摂動を振り、反復の数の幅を比べる (1 スレッド、反復だけを見るので並列可)。
python3 sweep.py <LP の置き場> <テストのバイナリ> <秒> <並列> <出力.jsonl> <LP 名> ... 。続きから回る。
当方は TwoStageLp の冷えた始動 (cut_lp_debug)、HiGHS は前処理なし・双対単体法 (rootlp_iter_20261211/hlp.py)。
環境変数 ARMS=<腕,…> で腕を絞る。
札 t:* は屑捨て (LU_TINY_HS=1i・LU_BTRAN_TINY=1) つき、d:* はなし。"""
import json, os, re, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
D, B, TL, J, OUT = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5]
T = "ENOMOTO_LU_TINY_HS=1i ENOMOTO_LU_BTRAN_TINY=1 "; P = "ENOMOTO_T_PERTURB_FACTOR="
O = {"d:def": "", "d:p0": P + "0", "t:def": T, **{f"t:p{v}": T + P + v for v in ("0", "0.3", "0.5", "0.9", "1.1", "2", "3")},
     "t:hd1": T + "ENOMOTO_SIMPLEX_HARRIS_D=1", "t:h1e-10": T + "ENOMOTO_T_HARRIS_RATIO_TOL=1e-10", "t:rb0": T + "ENOMOTO_LU_REFAC_BAL=0"}
K = "dual_simplex_cost_perturbation_multiplier="
H = {**{f"H:s{s}": f"random_seed={s}" for s in range(6)}, **{f"H:p{v}": K + v for v in ("0", "0.3", "3")}}
e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(OPENBLAS_NUM_THREADS="1", LD_LIBRARY_PATH="/usr/local/lib")
done = {(r["lp"], r["arm"]) for r in map(json.loads, open(OUT))} if os.path.exists(OUT) else set(); lk = threading.Lock()
def one(x):
    p, a = x; f = f"{D}/{p}"; d = {"lp": p, "arm": a}
    if a in O:
        t = subprocess.run([B, "cut_lp_debug", "--ignored", "--nocapture"], env=dict(e, CUTLP=f, CUTLP_COLD="1", CUTLP_TIME=TL, **dict(v.split("=", 1) for v in O[a].split())), capture_output=True, text=True); t = t.stdout + t.stderr
        m = re.search(r"status=(\w+)\S* iters=(\d+) time=([\d.]+)s.*?obj=(\S+)", t)
        d.update(status=m[1], iters=int(m[2]), secs=float(m[3]), obj=float(m[4])) if m else d.update(err=t[-300:])
    else:
        t = subprocess.run([sys.executable, "-I", f"{R}/analysis/rootlp_iter_20261211/hlp.py", f + ".mps", TL] + H[a].split(), env=e, capture_output=True, text=True)
        d.update(json.loads(t.stdout.strip().splitlines()[-1])) if t.stdout.strip() else d.update(err=t.stderr[-300:])
    with lk:
        open(OUT, "a").write(json.dumps(d) + "\n"); print(d, flush=True)
with ThreadPoolExecutor(J) as ex: list(ex.map(one, [(p, a) for p in sys.argv[6:] for a in (os.environ["ARMS"].split(",") if "ARMS" in os.environ else (*O, *H)) if (p, a) not in done]))
