"""4 の公開解の確かめ。python3 pubsol.py <出力.jsonl> <並列> [問題,..]
(1) 入口: MIPLIB の公開の解 (番号 1〜3) を、元の問題に部品 (bmrc) をかけた後の行と境界が破る量。(2) 後: 当方の前処理の後の問題を書き出し、HiGHS の解 (20 秒。数えで当たった問題だけ) を同じように当てる。
許容は締める前の破れと比べて読む (公開の解そのものが 1e-6 ほど破ることがある)。"""
import gzip, json, os, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import highspy
H = Path(__file__).resolve().parent; W = H.parents[1]; G = Path("/home/user/grp"); D = G / "sol"; D.mkdir(exist_ok=True); out = Path(sys.argv[1]); s = json.load(open(W / "analysis/formgen_20270102/sets.json")); V = os.environ.get("GRPV", str(G / "v2"))
P = sys.argv[3].split(",") if len(sys.argv) > 3 else sorted(s["used"] + s["hold"], key=lambda p: (W / f".miplib_cache/{p}.mps").stat().st_size)
C = [json.loads(l) for l in open(H / "census.jsonl")] + [json.loads(l) for l in open(H / "ties.jsonl")]; HIT = {r["p"] for r in C if any(r.get(k, {}).get(f) for k in ("b", "bm", "r", "c") for f in ("cont", "int", "fixed", "ties", "gone", "coefs"))}
done = {json.loads(l)["p"] for l in open(out)} if out.exists() else set()
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=V + "/python", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_REORDER="0", ENOMOTO_MIP_FOLD="0")
def ours(f, sec, **k): return subprocess.run([sys.executable, str(W / "analysis/rel240g_20261228/worker.py"), "ours", str(f), str(sec), "1", "1e-4"], env=env | k, capture_output=True, text=True, errors="replace", cwd="/", timeout=400).stderr
def chk(f, x, post=False):
    t = tempfile.mktemp(dir=D); Path(t).write_text("\n".join(map(repr, x))); e = ours(f, 1, ENOMOTO_MIP_GRPACT="bmrce", ENOMOTO_MIP_DIAG_GRPACT="sol:" + t); os.unlink(t)
    m = re.search(r"GRPACT-SOL entry before (\S+) after (\S+) infeasible (\w+)", e); g = re.search(r"MIP: GRPACT entry: (.*)", e); return [float(m[1]), float(m[2]), m[3]] if m else None, g and g[1][:300]
def names(f): h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(f)); return h, h.getLp().col_names_
def one(p):
    r = dict(p=p, pub=[]); f = W / f".miplib_cache/{p}.mps"
    try:
        h, N = names(f)
        for k in (1, 2, 3):
            q = D / f"{p}.{k}.sol.gz"
            if not q.exists():
                c = subprocess.run(["curl", "-sf", f"https://miplib.zib.de/downloads/solutions/{p}/{k}/{p}.sol.gz"], capture_output=True)
                if c.returncode or c.stdout[:2] != b"\x1f\x8b": break
                q.write_bytes(c.stdout)
            d = {}
            for l in gzip.decompress(q.read_bytes()).decode().splitlines():
                t = l.split()
                if len(t) >= 2 and l[0] != "#" and t[0] != "=obj=":
                    try: d[t[0]] = float(t[1])
                    except ValueError: pass
            v, g = chk(f, [d.get(n, 0.0) for n in N]); r["pub"].append(v); r["g"] = g
        if not r["pub"]: r["g"] = chk(f, [0.0] * len(N))[1]  # 公開の解が無ければ、入口で締まる数だけ
        if p not in HIT: open(out, "a").write(json.dumps(r) + "\n"); return r
        t = D / f"{p}.pre.mps"; ours(f, 300, ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2=str(t), ENOMOTO_MIP_DEBUG_STOP_PRESOLVED="2")
        if t.exists():
            h, N = names(t); h.setOptionValue("threads", 1); h.setOptionValue("time_limit", 20.0); h.setOptionValue("mip_rel_gap", 0.01); h.run()
            if h.getInfo().primal_solution_status == 2: r["post"], r["pg"] = chk(t, list(h.getSolution().col_value))
            t.unlink()
    except Exception as e: r["err"] = repr(e)[:200]
    open(out, "a").write(json.dumps(r) + "\n"); return r
with ThreadPoolExecutor(int(sys.argv[2])) as ex:
    for r in ex.map(one, [p for p in P if p not in done]): print(r["p"], r["pub"], r.get("post"), r.get("err"), flush=True)
R = [json.loads(l) for l in open(out)]; b = [(r["p"], v) for r in R for v in r["pub"] + [r.get("post")] if v and (v[2] == "true" or v[1] > max(1e-6, 2 * v[0]))]
print("問題", len(R), "公開の解", sum(len(r["pub"]) for r in R), "後", sum(bool(r.get("post")) for r in R), "破れ", b)
