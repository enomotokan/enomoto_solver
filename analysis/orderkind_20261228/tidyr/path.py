"""試作の道筋の一致。同じ .so、1T・種 1・上限 300 秒、4 本並列 (秒は比べない)。
A: mas76 と neos-3572885-glina で A と ENOMOTO_MIP_REORDER=0 が同じ、札なしは違う。r: nursesched の 5 問の ×1 で r と札なしが同じ、q5 で r と l が同じ (札なしは違う)。
比べる物: 状態・目的・下界・節点、単体法の反復の行、延長の行、根の LP の行 (どれも秒を除く)。python3 tidyr/path.py run <出力.jsonl> / cmp <出力.jsonl>"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
N = ["nursesched-" + x for x in ("sprint02", "sprint-late03", "sprint-hidden09", "medium04", "medium-hint03")]
E = {"def": {}, "off": {"ENOMOTO_MIP_REORDER": "0"}, "A": {"ENOMOTO_MIP_REORDER_TIDY": "1"}, "l": {"ENOMOTO_MIP_CLQEXT_ORDER": "l"}, "r": {"ENOMOTO_MIP_CLQEXT_ORDER": "r"}}
J = [(p, v) for p in ("mas76", "neos-3572885-glina") for v in ("def", "off", "A")] + [(p, v) for p in N for v in ("def", "r")] + [(p + "__q5", v) for p in N for v in ("def", "l", "r")]
def one(j):
    p, v = j
    e = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(E[v], PYTHONPATH="/home/user/es_fix_so/tr", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1")
    r = subprocess.run([sys.executable, "/home/user/es_tip/scripts/run_miplib_benchmark.py", "--worker-ours", f"/home/user/enomoto_solver/.miplib_cache/{p}.mps", "--time-limit", "300", "--threads", "1"], env=e, capture_output=True, text=True, errors="replace")
    js = [l for l in r.stdout.splitlines() if l.startswith("{")]; x = json.loads(js[-1]) if js else {"status": f"crash {r.returncode}"}
    L = [re.sub(r"\d+\.\d+ ?s\b", "", l) for l in r.stderr.splitlines() if re.search(r"RANGECHK: dual simplex iterations|clique.*ext|CLQEXT|root LP|use reordered", l)]
    with open(sys.argv[2], "a") as f: f.write(json.dumps({"p": p, "v": v, "lines": L, **{k: x.get(k) for k in ("status", "objective", "bound", "nodes", "time")}}, ensure_ascii=False) + "\n")
if sys.argv[1] == "run":
    with ThreadPoolExecutor(4) as x: list(x.map(one, J))
else:
    R = {(r["p"], r["v"]): r for r in map(json.loads, open(sys.argv[2]))}
    for p, a, b in [(p, a, "off") for p in ("mas76", "neos-3572885-glina") for a in ("A", "def")] + [(p, "r", "def") for p in N] + [(p + "__q5", "r", w) for p in N for w in ("l", "def")]:
        x, y = R[p, a], R[p, b]; d = [k for k in ("status", "objective", "bound", "nodes") if x[k] != y[k]]
        i = next((i for i, (s, t) in enumerate(zip(x["lines"], y["lines"])) if s != t), None)
        print(p, a, "と", b, "| 結果の違い", {k: (x[k], y[k]) for k in d}, "| 比べた行", len(x["lines"]), len(y["lines"]), "最初に違う行", None if i is None else (x["lines"][i][:160], y["lines"][i][:160]), "|", x["status"], x["objective"], x["nodes"], round(x["time"] or 0), round(y["time"] or 0))
