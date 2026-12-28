"""門 h の開閉を、札なしと案 A (ENOMOTO_MIP_REORDER_TIDY=1) で同じ .so で数える。入口の門の行だけを読む (上限 0.2 秒で止める)。
入力: 元の並びの全部 (gate_240・gate_88・gate_h の ×1)、合成の q1・q2 (gate_h)、実測の q5〜q8 (res_conf・res_q78)。
python3 tidyr/gate.py run <出力.jsonl> / cmp <出力.jsonl>"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
H = os.path.dirname(os.path.abspath(__file__)) + "/.."; P = "/home/user/enomoto_solver/.miplib_cache/"
syn = [l.split()[0] for l in open(f"{H}/gate_h.txt")]
x1 = {l.split()[0] for f in ("gate_h", "gate_88", "gate_240") for l in open(f"{H}/{f}.txt")}
real = {r["problem"] for f in ("res_conf_t1", "res_q78_t1") for r in map(json.loads, open(f"{H}/{f}.jsonl"))}
A = sorted(x1 | set(syn) | real)
def one(j):
    p, v = j
    e = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(PYTHONPATH="/home/user/es_fix_so/tr", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_THREADS="1")
    if v == "A": e["ENOMOTO_MIP_REORDER_TIDY"] = "1"
    r = subprocess.run([sys.executable, "/home/user/es_tip/scripts/run_miplib_benchmark.py", "--worker-ours", f"{P}{p}.mps", "--time-limit", "0.2", "--threads", "1"], env=e, capture_output=True, text=True, errors="replace")
    g = re.findall(r"REORDER h gate: .*", r.stderr); u = re.findall(r"use (original|reordered)", r.stderr)
    with open(sys.argv[2], "a") as f: f.write(json.dumps({"p": p, "v": v, "gate": re.sub(r" \(.*?s\)$", "", g[0]) if g else None, "use": u[0] if u else None}) + "\n")
if sys.argv[1] == "run":
    with ThreadPoolExecutor(4) as x: list(x.map(one, [(p, v) for p in A for v in ("def", "A")]))
else:
    R = {(r["p"], r["v"]): r for r in map(json.loads, open(sys.argv[2]))}
    print("入力", len(A), "| 門の行なし", [k for k, r in R.items() if not r["gate"]])
    o = lambda p, v: bool(R[p, v]["gate"] and "open" in R[p, v]["gate"])
    for n, L in (("合成 ×1", [p for p in syn if "__q" not in p]), ("合成 q", [p for p in syn if "__q" in p]), ("実測 ×1", [p for p in real if "__q" not in p]), ("実測 q5〜q8", [p for p in real if "__q" in p]), ("元の並びの全部", [p for p in x1 if "__q" not in p])):
        L = sorted(set(L)); print(n, len(L), "| 開く 札なし", sum(o(p, "def") for p in L), "→ A", sum(o(p, "A") for p in L), "| 並べ直す", sum(R[p, "def"]["use"] == "reordered" for p in L), "→", sum(R[p, "A"]["use"] == "reordered" for p in L), "| 変わる", [p for p in L if (o(p, "def"), R[p, "def"]["use"]) != (o(p, "A"), R[p, "A"]["use"])])
    print("変わる入力の門の行")
    for p in A:
        if (R[p, "def"]["gate"], R[p, "def"]["use"]) != (R[p, "A"]["gate"], R[p, "A"]["use"]): print(" ", p, "|", R[p, "def"]["gate"], R[p, "def"]["use"], "|", R[p, "A"]["gate"], R[p, "A"]["use"])
