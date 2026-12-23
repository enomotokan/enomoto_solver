"""nodesep 5.21: fuzz_smallcoef (analysis/highsfix_20261211/fuzz_smallcoef.py) の問題を当方だけで解き、種ごとの (状態, 最適値, 解が元の行を満たすか) を 1 行ずつ出す。
highspy がない台で、同じ問題を 2 つの設定 (例: ENOMOTO_T_DUAL_RANGE_CHECK=1 と =2) で解いた結果を突き合わせるのに使う (比べ先は A2 の既定の結果)。
python3 fuzz_cmp.py 問題数 [開始の種] > out.jsonl"""
import json, os, sys
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../highsfix_20261211/fuzz_smallcoef.py")).read()
src = src.replace("import highspy\n", "").replace('print("HIGHSPY:", importlib.metadata.version("highspy"), file=sys.stderr)\n', "")
src = src[: src.index("N = int(sys.argv[1])")]
ns = {"__name__": "fuzz_smallcoef"}
exec(compile(src, "fuzz_smallcoef.py", "exec"), ns)
N = int(sys.argv[1]); s0 = int(sys.argv[2]) if len(sys.argv) > 2 else 0
for s in range(s0, s0 + N):
    lp = ns["gen"](s)
    st, v, x = ns["ours"](lp)
    print(json.dumps({"seed": s, "status": st, "obj": v, "feasible": x is not None and ns["feasible"](lp, x)}), flush=True)
