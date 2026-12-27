"""札を切った版と、試作を抜いた土台の版の道筋が一致するか (P58 の ×1、1T・種 1・60 秒。秒は比べないので 3 並列)。
python3 offpath.py <版の作業木> <土台の作業木> <記録の置き場> <出力.jsonl>
時間切れでない問題は結果と最後の途中経過 (ノード・LP 反復数) を、時間切れの問題は同じノード数で出た途中経過の行を比べる"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
A, B, O, OUT = sys.argv[1:5]; R = Path(__file__).resolve().parents[2]; os.makedirs(O, exist_ok=True)
P = json.loads((R / "analysis/lcggain_20261208/p58.json").read_text())
RX = re.compile(r"nodes +(\d+) open +(\d+) lb (\S+) ub (\S+) lp_iters (\d+) sb_iters (\d+) sb_lps (\d+).*?node_iters (\d+).*?heur_iters (\d+)")
def run(j):
    p, t = j; W = {"off": A, "base": B}[t]
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=W + "/python", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1")
    r = subprocess.run([sys.executable, W + "/scripts/run_miplib_benchmark.py", "--worker-ours", f"{R}/.miplib_cache/{p}.mps", "--time-limit", "60", "--threads", "1"], env=e, cwd="/", capture_output=True, text=True)
    open(f"{O}/{p}_{t}.err", "w").write(r.stderr); js = [l for l in r.stdout.splitlines() if l.startswith("{")]
    return j, (json.loads(js[-1]) if js else {"status": "crash"}), [m.groups() for m in map(RX.search, r.stderr.splitlines()) if m]
X = {}
with ThreadPoolExecutor(3) as ex:
    for j, r, l in ex.map(run, [(p, t) for p in P for t in ("off", "base")]): X[j] = r, l
K = ("status", "nodes", "objective", "bound", "root_bound", "root_lp_value"); n = [0] * 4
with open(OUT, "w") as f:
    for p in P:
        (a, x), (b, y) = X[p, "off"], X[p, "base"]
        done = all(r.get("status") not in ("time_limit", "crash") for r in (a, b))
        dx, dy = {}, {}
        for d, l in ((dx, x), (dy, y)):
            for g in l: d.setdefault(g[0], set()).add(g[1:])
        com = set(dx) & set(dy); bad = [k for k in com if not (dx[k] <= dy[k] or dy[k] <= dx[k])]
        ok = (all(a.get(k) == b.get(k) for k in K) and x[-1:] == y[-1:]) if done else not bad
        n[0 if done and ok else 1 if done else 2 if ok else 3] += 1
        f.write(json.dumps(dict(p=p, done=done, ok=ok, off={k: a.get(k) for k in K}, base={k: b.get(k) for k in K}, last=[x[-1:], y[-1:]], common=len(com), bad=len(bad))) + "\n")
        if not ok or not done: print(p, "解けた" if done else "時間切れ", "一致" if ok else "違う", {k: (a.get(k), b.get(k)) for k in K if a.get(k) != b.get(k)}, "共通の行", len(com), "食い違い", len(bad), x[-1:], y[-1:])
print("解けて一致 %d・解けて違う %d・時間切れで共通の行が一致 %d・違う %d" % tuple(n))
