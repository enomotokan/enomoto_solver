"""段 1 の数え (診断 ENOMOTO_MIP_CYCRULE_DIAG): python count.py 並列 上限秒 出力.jsonl [問題 ...]。1 スレッド・種 1。済みは飛ばす"""
import subprocess, sys, json, os, time, re
from concurrent.futures import ThreadPoolExecutor
D = os.path.dirname(os.path.abspath(__file__)); R = D + "/../.."; C = R + "/.miplib_cache/"; SRC = os.environ.get("CYC_SRC", "/home/user/es_cyc")
par, tl, out = int(sys.argv[1]), float(sys.argv[2]), sys.argv[3]
names = sys.argv[4:] or [l.strip() for l in open(D + "/../reform_20261229/1_flowsplit/names.txt")]; have = {json.loads(l)["p"] for l in open(out)} if os.path.exists(out) else set()
names = sorted((p for p in names if p not in have), key=lambda p: os.path.getsize(C + p + ".mps"))
def one(p):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(PYTHONPATH=SRC + "/python", OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_CYCRULE_DIAG="1"); t0 = time.time()
    try: o = subprocess.run([sys.executable, R + "/analysis/rel240g_20261228/worker.py", "ours", C + p + ".mps", str(tl), "1", "1e-4"], env=env, capture_output=True, text=True, timeout=3 * tl + 60); L, E = o.stdout, o.stderr
    except subprocess.TimeoutExpired as x: L, E = "", (x.stderr or b"").decode()
    r = dict(p=p, tl=tl, wall=round(time.time() - t0, 1)); j = [l for l in L.splitlines() if l.startswith("{")]; r.update(json.loads(j[-1]) if j else dict(status="none", err=E[-200:]))
    g = [tuple(map(int, m)) for m in re.findall(r"CYCRULE graph nodes (\d+) edges (\d+) comps (\d+)", E)]; r["graph"] = g
    for k in ("tree", "lcg"):
        m = re.findall(rf"CYCRULE {k} (.*)", E)
        if m: w = m[-1].split(); r[k] = {a: int(b) for a, b in zip(w[::2], w[1::2])}
    open(out, "a").write(json.dumps(r, ensure_ascii=False) + "\n")
with ThreadPoolExecutor(par) as ex: list(ex.map(one, names))
print("終わり", len(names))
