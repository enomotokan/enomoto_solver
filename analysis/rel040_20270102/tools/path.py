"""B3 の 1T の道筋を、計測に残した B の 1T の走と比べる: path.py <x1|q1> <並列の数>。B が上限の中で終わった問題だけ (上限に当たった走は秒で道筋が揺れるので、別に全部測り直す)。
終わり方・節の数・解の値・下界のどれかが違えば「変わる」。並列で走らせるので秒は見ない (上限は 900 秒)。結果は /home/user/rel040/path_<組>.jsonl (終わってから記録の置き場へ写す)"""
import json, os, subprocess, sys; from concurrent.futures import ThreadPoolExecutor; from pathlib import Path
V = Path("/home/user/rel040"); H = Path(__file__).resolve().parents[1]; C = H.parents[1] / ".miplib_cache"; q = sys.argv[1]; O = V / f"path_{q}.jsonl"
B = {r["problem"]: r for r in map(json.loads, open(V / "runs.jsonl")) if (r["set"], r["th"], r["ver"]) == (q, 1, "B") and r["status"] != "time_limit"}; done = {json.loads(l)["problem"] for l in open(O)} if O.exists() else set()
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_") and k != "PYTHONPATH"}; env["OPENBLAS_NUM_THREADS"] = "1"
def f(p, ver="B3"):
    o = subprocess.run([sys.executable, str(H / "tools/w.py"), str(V / ver), str(C / f"{p}.mps" if q == "x1" else V / f"q1/{p}.mps"), "900", "1", "mip"], cwd="/", env=env, capture_output=True, text=True).stdout
    return json.loads([l for l in o.splitlines() if l.startswith("{")][-1])
K = ("status", "nodes", "obj", "bound")
def go(p):
    r = f(p); same = all(r[k] == B[p][k] for k in K); d = dict(problem=p, same=same, B={k: B[p][k] for k in K}, B3=r)
    if not same: d["B_again"] = f(p, "B")  # B 自身が同じ道筋を再現するか
    open(O, "a").write(json.dumps(d) + "\n"); print(p, "同じ" if same else f"変わる {d}", flush=True)
with ThreadPoolExecutor(int(sys.argv[2])) as E: list(E.map(go, [p for p in B if p not in done]))
