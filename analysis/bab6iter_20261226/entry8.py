"""大きい LP で、当方の LP の入口の Ruiz の尺度あり (def)・なし (ruiz0) と HiGHS (前処理あり、種 0〜2) の反復を比べる (整数を外した元の LP、1T、3 並列、反復だけを見る)。
python3 entry8.py <作業木> <置き場> <秒> <出力.jsonl> <問題> ...。当方は屑捨てつき。続きから回る。"""
import json, os, re, subprocess, sys, threading, highspy
from concurrent.futures import ThreadPoolExecutor
A = os.path.dirname(os.path.abspath(__file__)); R = os.path.dirname(os.path.dirname(A)); W, L, TL, OUT = sys.argv[1:5]; ps = sys.argv[5:]
e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; e["OPENBLAS_NUM_THREADS"] = "1"
for p in ps:
    f = f"{L}/{p}.mps"
    if os.path.exists(f): continue
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(f"{R}/.miplib_cache/{p}.mps"); lp = h.getLp(); lp.integrality_ = []
    g = highspy.Highs(); g.setOptionValue("output_flag", False); g.passModel(lp); g.writeModel(f)
done = {(r["p"], r["arm"]) for r in map(json.loads, open(OUT))} if os.path.exists(OUT) else set(); lk = threading.Lock()
def one(x):
    p, a = x; f = f"{L}/{p}.mps"; d = {"p": p, "arm": a}
    if a[0] == "o":
        q = dict(e, ENOMOTO_LU_TINY_HS="1i", ENOMOTO_LU_BTRAN_TINY="1", ENOMOTO_DEBUG_EXT_ITERS="1", **({"ENOMOTO_T_RUIZ_ITERS": "0"} if a == "o:ruiz0" else {}))
        try: t = subprocess.run([sys.executable, A + "/lpentry.py", W, f], env=q, capture_output=True, text=True, timeout=float(TL)).stderr
        except subprocess.TimeoutExpired as z: t = (z.stderr or b"").decode(errors="replace")
        d["iters"] = sum(map(int, re.findall(r"main_loop_iters=(\d+)", t))); d["polish"] = sum(map(int, re.findall(r"polish_iters=(\d+)", t))); m = re.search(r"^LPENTRY (\S+) (\S+) (\S+)", t, re.M)
        d.update(status=m[1], obj=m[2], secs=float(m[3])) if m else d.update(status="timeout")
    else:
        t = subprocess.run([sys.executable, "-I", R + "/analysis/rootlp_iter_20261211/hlp.py", f, TL, "presolve=on", "random_seed=" + a[-1]], env=e, capture_output=True, text=True); d.update(json.loads(t.stdout.strip().splitlines()[-1]))
    with lk: open(OUT, "a").write(json.dumps(d) + "\n"); print(d, flush=True)
with ThreadPoolExecutor(3) as ex: list(ex.map(one, [(p, a) for p in ps for a in ("o:def", "o:ruiz0", "H:s0", "H:s1", "H:s2") if (p, a) not in done]))
