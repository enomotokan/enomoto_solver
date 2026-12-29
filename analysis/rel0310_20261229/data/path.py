"""P58 の 1T の道筋の比べ: python3 path.py 作業の置き場 一覧 出力.jsonl ノード上限 秒 版... [-j 並列]。4 本並べて解き、状態・値・下界・ノード数・根の値・最初の解を版ごとに比べる。
秒は比べない (並べて走らせるため)。秒の上限に当たった問題は「時間」と分けて出す。続きから回る。"""
import json, os, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
S, lst, out, nl, tl, *arms = sys.argv[1:]; R = "/home/user/enomoto_solver"; K = ("status", "objective", "bound", "nodes", "root_bound", "root_lp_value", "first_solution_objective")
rows = [json.loads(l) for l in open(out)] if os.path.exists(out) else []; done = {tuple(r[:2]) for r in rows}; lk = threading.Lock(); names = sorted(set(open(lst).read().split()))
def one(na):
    n, a = na; e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(PYTHONPATH=f"{S}/{a}/python", OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_NODE_LIMIT=nl)
    r = subprocess.run([sys.executable, R + "/scripts/run_miplib_benchmark.py", "--worker-ours", f"{S}/miplib/{n}.mps", "--time-limit", tl, "--threads", "1"], env=e, capture_output=True, text=True, errors="replace", cwd="/")
    q = next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")), {}); rec = [n, a, {k: q.get(k) for k in K}, q.get("time")]
    with lk:
        rows.append(rec); open(out, "a").write(json.dumps(rec) + "\n")
with ThreadPoolExecutor(4) as ex: list(ex.map(one, [(n, a) for n in names for a in arms if (n, a) not in done]))
D = {(r[0], r[1]): r for r in rows}; base = arms[0]
for a in arms[1:]:
    ch = [n for n in names if D[n, base][2] != D[n, a][2]]; t = [n for n in ch if "time_limit" in (D[n, base][2]["status"], D[n, a][2]["status"])]
    print(f"{base} と {a}: 同じ {len(names) - len(ch)}、違う {len(ch) - len(t)}: {[n for n in ch if n not in t]}、時間に当たって違う {t}")
