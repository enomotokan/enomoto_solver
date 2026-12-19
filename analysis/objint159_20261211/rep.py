"""fuzz_objint の種 159 (analysis/lcgbank1t_20261210 で 4T の not_solved) を同じ形で n 回解き、状態・目的値と、ログの終わりの様子を 1 行ずつ出す。
使い方 (リポジトリの根から): python analysis/objint159_20261211/rep.py [回数 10] [スレッド数 4] [種 159] [--log ディレクトリ]
ENOMOTO_* は外から足したものをそのまま使う (切り分けで印を =0 にするため)。ENOMOTO_MIP_REL_GAP=1e-9 は fuzz.sh と同じく付ける。"""
import os, sys, re
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "objint_20261112"))
args = [a for a in sys.argv[1:] if not a.startswith("--")]
n = int(args[0]) if len(args) > 0 else 10
th = args[1] if len(args) > 1 else "4"
seed = int(args[2]) if len(args) > 2 else 159
logdir = sys.argv[sys.argv.index("--log") + 1] if "--log" in sys.argv else None
os.environ["ENOMOTO_MIP_THREADS"] = th
os.environ.setdefault("ENOMOTO_MIP_REL_GAP", "1e-9")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import fuzz_objint as F
lp = F.gen(seed)
hs, hv = F.highs(lp)
print(f"HiGHS {hs} {hv}")
cnt = {}
for i in range(n):
    st, ob, x = F.ours(lp)
    log = F.LASTLOG[0]
    if logdir:
        os.makedirs(logdir, exist_ok=True)
        open(os.path.join(logdir, f"run{i}.log"), "w").write(log)
    tail = [l for l in log.splitlines() if l.strip()][-1:] 
    nodes = F.NODES[-1]
    cnt[st] = cnt.get(st, 0) + 1
    print(f"{i}: {st} {ob!r} nodes {nodes} | {tail[0][:160] if tail else ''}", flush=True)
print("集計:", cnt)
