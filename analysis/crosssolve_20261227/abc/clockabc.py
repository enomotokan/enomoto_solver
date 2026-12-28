"""時計を変えても 1T の道筋が同じかを P58 で見る: python3 clockabc.py <版の python 置き場> 出力.jsonl 札の値 [並列 4] [問題,...]
札の値 = ENOMOTO_MIP_DET1T (`-` なら既定)。対象は ../rcrow/res_ab.jsonl の既定で解けた ×1 の問題。制限時間は仮の時計に掛からない 1e6 秒。
時計は 5 通り (環境変数 CLK=freeze,... で絞る): 止める・1 回の読みで 1 µs (仮の普通)・1 回で 100 µs (早く進む)・乱数の遅れ 2 種。(状態・値・下界・節点・反復) を比べる。
「速さ」= 仮の時計の進み ÷ 実時間 (10 を超えると、手間の上限の 10 倍に置いた壁時計の番人が働きうる)。"""
import json, os, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.abspath(H + "/../../..")
if sys.argv[1] == "--one":
    sys.path.insert(0, R + "/scripts")
    from enomoto_solver import benchmark_highs as bh
    m = bh._read_our_model(__import__("pathlib").Path(f"{R}/.miplib_cache/{sys.argv[2]}.mps"))[0]
    import time; a, b = time.monotonic(), time.time()
    r = m.solve(None, False, 1e6, 1e-4, None, 1)
    print("##%.3f" % ((time.monotonic() - a) / max(time.time() - b, 1e-3)))
    print("@@" + json.dumps([repr(r.get(k)) for k in ("status", "objective", "best_bound", "nodes", "lp_iterations")])); sys.exit()
py, out, q = sys.argv[1:4]; par = int(sys.argv[4]) if len(sys.argv) > 4 else 4
A = [json.loads(l) for l in open(H + "/../rcrow/res_ab.jsonl")]
P = sys.argv[5].split(",") if len(sys.argv) > 5 else [r["problem"] for r in A if r["tag"] == "rc_def" and "__" not in r["problem"] and r["result"]["status"] == "optimal"]
tmp = tempfile.mkdtemp(); subprocess.run(["gcc", "-O2", "-shared", "-fPIC", "-o", tmp + "/v.so", H + "/../clock/vclock.c", "-ldl"], check=True)
C = {"freeze": {"VC_FREEZE": "1"}, "1us": {}, "100us": {"VC_STEP": "100000"}, "rnd1": {"VC_SEED": "1"}, "rnd2": {"VC_SEED": "2"}}
if os.environ.get("CLK"): C = {c: C[c] for c in os.environ["CLK"].split(",")}
def run(a):
    p, c = a; x = []
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(LD_PRELOAD=tmp + "/v.so", PYTHONPATH=py, OPENBLAS_NUM_THREADS="1", **C[c])
    if q != "-": e["ENOMOTO_MIP_DET1T"] = q
    try: r = subprocess.run([sys.executable, __file__, "--one", p], env=e, capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired: v = "時間切れ"
    else: x = [float(l[2:]) for l in r.stdout.splitlines() if l.startswith("##")]; v = ([l[2:] for l in r.stdout.splitlines() if l.startswith("@@")] or [f"異常 {r.returncode} {r.stderr[-200:]}"])[0]
    with open(out, "a") as f: f.write(json.dumps({"p": p, "c": c, "q": q, "v": v, "速さ": x[0] if x else None}, ensure_ascii=False) + "\n")
    return v
J = [(p, c) for p in P for c in C]
with ThreadPoolExecutor(par) as ex: V = dict(zip(J, ex.map(run, J)))
bad = [p for p in P if len({V[p, c] for c in C}) > 1]
for p in bad: print("違い", p, *(f"{c}: {V[p, c]}" for c in C), sep="\n   ")
print(f"札 {q}: {len(P)} 問、時計で違う数 {len(bad)}、時間切れ {sum(v == '時間切れ' for v in V.values())}")
