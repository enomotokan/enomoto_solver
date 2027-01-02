"""手伝いの台の版の確かめ: python3 setup_check.py <版の python/>。3a (1 台目) で 15 秒以内に解け、分枝した組を 8 つ選んで同じ設定で解き、状態・節の数・目的値・下界が 1 台目の記録と同じかを見る。秒は見ない。"""
import json, os, subprocess, sys
from arms import env_of
H = os.path.dirname(os.path.abspath(__file__)); D = {}
for l in open(H + "/path1.jsonl"): d = json.loads(l); D[d["p"], d["arm"]] = d["r"]
def pick():
    C = sorted((p, a) for (p, a), r in D.items() if r and r["nodes"] > 20 and 2 < r["time"] < 15 and a != "def2" and (a == "def" or (D[p, "def"] and D[p, "def"]["nodes"] != r["nodes"]))); S = []
    for p, _ in C:   # 問題ごとに、まだ少ない手を 1 つ
        if all(x != p for x, _ in S): S.append(min(((p, a) for x, a in C if x == p), key=lambda z: (sum(y == z[1] for _, y in S), z)))
    return S[:8]
if __name__ == "__main__":
    bad = 0
    for p, a in pick():
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(OPENBLAS_NUM_THREADS="1", PYTHONHASHSEED="0", PYTHONPATH=sys.argv[1], ENOMOTO_T_MIP_SEED="1", **env_of(a))
        r = json.loads(subprocess.run([sys.executable, H + "/../rel240g_20261228/worker.py", "ours", f"/home/user/mps_bench/{p}.mps", "300", "1", "1e-4"], env=env, capture_output=True, text=True, cwd="/").stdout.splitlines()[-1])
        ok = all(r[k] == D[p, a][k] for k in ("status", "nodes", "objective", "bound")); bad += not ok; print("同じ" if ok else "違う", p, a, r["nodes"], D[p, a]["nodes"])
    print("CHECK OK" if not bad else f"CHECK NG {bad} 組が違う")
