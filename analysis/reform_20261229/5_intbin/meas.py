"""書き出した問題の腕ごとの測り: python meas.py 書き出しの置き場 出力.jsonl 並列数 秒 スレッド ノードの上限(0=なし) 腕,.. 種,.. [問題 ...]
腕 = base|ext|sub|str、後ろに @割合 で増やしてよい非零の上限、+名前=値 で環境変数。済みの (問題, 腕, 種, 秒, スレッド, ノード) は飛ばす。書き換えた MPS は測ったら消す"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
D = os.path.dirname(os.path.abspath(__file__)); RT = D + "/../../.."; P, OUT, par, tl, th, nl = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4], sys.argv[5], int(sys.argv[6]); arms, seeds = sys.argv[7].split(","), sys.argv[8].split(",")
sys.path.insert(0, D)
names = sys.argv[9:] or [f[:-4] for f in os.listdir(P) if f.endswith(".mps") and "~" not in f]; names.sort(key=lambda p: os.path.getsize(f"{P}/{p}.mps"))
key = lambda r: (r["p"], r["arm"], r["seed"], r["tl"], r["th"], r["nl"]); have = {key(json.loads(l)) for l in open(OUT)} if os.path.exists(OUT) else set()
def one(t):
    p, arm, s = t; r = dict(p=p, arm=arm, seed=s, tl=tl, th=th, nl=nl)
    if key(r) in have: return
    form, *ev = arm.split("+"); form, _, cap = form.partition("@"); f = f"{P}/{p}.mps"; g = f
    if form != "base":
        g = f"{P}/{p}~{arm.replace('/', '_')}~{s}.mps"; q = subprocess.run([sys.executable, D + "/rw.py", f, g, form] + ([cap] if cap else []), capture_output=True, text=True); r["rw"] = q.stdout.strip() or q.stderr[-200:]
        if not os.path.exists(g) or r["rw"].startswith("0 "): r["skip"] = 1
    if not r.get("skip"):
        e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(PYTHONPATH=os.environ.get("IB_PY", RT + "/python"), LD_LIBRARY_PATH="/usr/local/lib", OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=s); e.update(x.split("=", 1) for x in ev)
        if nl: e["ENOMOTO_MIP_NODE_LIMIT"] = str(nl)
        try: o = subprocess.run([sys.executable, RT + "/analysis/rel240g_20261228/worker.py", "ours", g, tl, th, "1e-4"], env=e, cwd="/", capture_output=True, text=True, timeout=float(tl) * 2 + 60); L = [l for l in o.stdout.splitlines() if l.startswith("{")]; r.update(json.loads(L[-1]) if L else dict(err=o.stderr[-300:]))
        except subprocess.TimeoutExpired: r["err"] = "timeout"
    if g != f and os.path.exists(g): os.remove(g)
    open(OUT, "a").write(json.dumps(r, ensure_ascii=False) + "\n")
with ThreadPoolExecutor(par) as ex: list(ex.map(one, [(p, a, s) for p in names for s in seeds for a in arms]))
print("終わり")
