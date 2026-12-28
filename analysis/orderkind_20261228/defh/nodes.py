"""門 h を既定にしたときに道筋が変わる問題の一覧。同じ .so で 既定 (= h) と ENOMOTO_MIP_REORDER=0 を 1T・種 1・60 秒で流し、節点・反復・目的を比べる。
python3 nodes.py run <出力.jsonl> / python3 nodes.py cmp <出力.jsonl>。対象: ×1 で門が開いた問題の全部 (gate_240・gate_88・gate_h) と、閉じた問題から決まった乱数 (種 1) で 40 問。
4 本並列なので秒は比べない。"""
import json, os, random, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
H = os.path.dirname(os.path.abspath(__file__)) + "/.."
G = {}
for f in ("gate_h", "gate_88", "gate_240"):
    for l in open(f"{H}/{f}.txt"):
        if "__q" not in l.split()[0] and (m := re.search(r"; (open|closed)", l)): G[l.split()[0]] = m[1]
O = sorted(p for p in G if G[p] == "open"); C = sorted(random.Random(1).sample(sorted(p for p in G if G[p] == "closed"), 40))
def one(j):
    p, v = j
    e = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH="/home/user/es_fix_so/defh", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1")
    if v == "off": e["ENOMOTO_MIP_REORDER"] = "0"
    r = subprocess.run([sys.executable, "/home/user/es_fix/scripts/run_miplib_benchmark.py", "--worker-ours", f"/home/user/enomoto_solver/.miplib_cache/{p}.mps", "--time-limit", "60", "--threads", "1"], env=e, capture_output=True, text=True, errors="replace")
    js = [l for l in r.stdout.splitlines() if l.startswith("{")]; x = json.loads(js[-1]) if js else {"status": f"crash {r.returncode}"}
    d = {"p": p, "v": v, "gate": G[p], "ro": re.findall(r"MIP: REORDER.*", r.stderr), "it": re.findall(r"RANGECHK: dual simplex iterations (\d+)", r.stderr), **{k: x.get(k) for k in ("status", "objective", "nodes", "time")}}
    with open(sys.argv[2], "a") as f: f.write(json.dumps(d) + "\n")
if sys.argv[1] == "run":
    with ThreadPoolExecutor(4) as x: list(x.map(one, [(p, v) for p in O + C for v in ("off", "def")]))
else:
    R = {(r["p"], r["v"]): r for r in map(json.loads, open(sys.argv[2]))}; ok = lambda r: str(r["status"]).lower() == "optimal"
    print("落ち", [k for k, r in R.items() if str(r["status"]).startswith("crash")], "| off で並べ直しの行が出た", [k for k, r in R.items() if k[1] == "off" and r["ro"]])
    for n, L in (("開いた", O), ("閉じた", C)):
        b = [p for p in L if ok(R[p, "off"]) and ok(R[p, "def"])]
        print(n, len(L), "| 両方で解けた", len(b), "| 片方だけ", [(p, R[p, "off"]["status"], R[p, "def"]["status"]) for p in L if ok(R[p, "off"]) != ok(R[p, "def"])], "| 目的が違う", [p for p in b if abs(R[p, "off"]["objective"] - R[p, "def"]["objective"]) > 1e-6 * max(1, abs(R[p, "off"]["objective"]))])
        d = [p for p in b if any(R[p, "off"][k] != R[p, "def"][k] for k in ("nodes", "it"))]; print("  節点か反復が違う", len(d))
        for p in d: print(f"    {p}: 節点 {R[p,'off']['nodes']} → {R[p,'def']['nodes']}、反復 {R[p,'off']['it'][:1]} → {R[p,'def']['it'][:1]}")
