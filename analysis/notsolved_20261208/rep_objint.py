"""fuzz_objint の 1 問 (種) を、本当のスレッド数で何回も解き、`not_solved` の回を数える: python rep_objint.py 種 回数 [スレッド数=4]
not_solved の回のログを logs/objint_<種>_<回>.log.gz に置く (コミットしない)。外の ENOMOTO_* はそのまま渡る (診断を付けるとき)。
結果の 1 行 (状態ごとの数) を res_objint.jsonl に足す。
環境変数 REP_GREP があれば、その文字列を含む回を状態ごとに数える (`grep`)。PYTHONPATH でビルドを選んだら `so` に書く。"""
import gzip, json, os, sys, time
from pathlib import Path
seed, K = int(sys.argv[1]), int(sys.argv[2])
th = sys.argv[3] if len(sys.argv) > 3 else "4"
os.environ["ENOMOTO_MIP_THREADS"] = th
D = Path(__file__).resolve().parent
sys.path.insert(0, str(D.parent / "objint_20261112"))
import fuzz_objint as fo  # noqa: E402
lp = fo.gen(seed)
hs, hz = fo.highs(lp)
(D / "logs").mkdir(exist_ok=True)
cnt = {}
grep = os.environ.get("REP_GREP")
gcnt = {}
t0 = time.time()
bad = []
for k in range(K):
    st, z, x = fo.ours(lp)
    cnt[st] = cnt.get(st, 0) + 1
    if grep and grep in fo.LASTLOG[0]:
        gcnt[st] = gcnt.get(st, 0) + 1
    if st != "optimal":
        with gzip.open(D / "logs" / f"objint_{seed}_t{th}_{k}.log.gz", "wt") as f:
            f.write(fo.LASTLOG[0])
        bad.append(k)
        print(f"run {k}: {st} obj {z} (HiGHS {hs} {hz})", flush=True)
env = {k: v for k, v in os.environ.items() if k.startswith("ENOMOTO_") and k not in ("ENOMOTO_MIP_THREADS", "ENOMOTO_MIP_LOG")}
row = {"seed": seed, "threads": int(th), "runs": K, "count": cnt, "bad_runs": bad, "env": env, "grep": grep, "grep_count": gcnt, "so": os.path.dirname(fo.Model.__module__ and sys.modules["enomoto_solver"].__file__), "secs": round(time.time() - t0, 1)}
with open(D / "res_objint.jsonl", "a") as f:
    f.write(json.dumps(row) + "\n")
print(json.dumps(row))
