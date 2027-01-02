"""2 つの版の 1T の道筋の比べ (P58 の元と並べ替え・r60): path4.py <前の版> <後の版> <x1|q1|r60> <並列>。同じ入力を 2 つの版で解き、終わり方・節・値・下界のどれかが違えば「変わる」。
上限に当たる問題は秒で道筋が揺れるので、節の数を LIM 個に切って比べる (木の初めまでの道筋)。節が LIM 未満で終わる問題は最後まで比べたことになる。変わった時は前の版をもう 1 度回し、自分と同じ道筋が出るかを見る (again_same が False なら揺れ)。
TL 秒に当たった問題は「決められない」。結果は /home/user/rel040/path_<前>_<後>_<組>.jsonl。秒は見ない"""
import json, os, subprocess, sys; from concurrent.futures import ThreadPoolExecutor; from pathlib import Path
V = Path("/home/user/rel040"); H = Path(__file__).resolve().parents[1]; C = H.parents[1] / ".miplib_cache"; LIM, TL = 3000, 600
if sys.argv[-1] == "x":  # 子: 版の道 入力 (節の数は LIM)
    sys.path.insert(0, sys.argv[1] + "/python"); from enomoto_solver import _core
    m = _core.PyModel(); m.read_mps(open(sys.argv[2]).read()); q = m.solve(None, False, float(TL), None, LIM, 1)
    print(json.dumps(dict(status=q["status"], nodes=q.get("nodes") or q.get("node_count"), obj=q.get("objective"), bound=q.get("best_bound", q.get("bound")), keys=sorted(q)))); sys.stdout.flush(); os._exit(0)
a, b, q, n = sys.argv[1:]; O = V / f"path_{a}_{b}_{q}.jsonl"; P = (H / ("r60.txt" if q == "r60" else "p58.txt")).read_text().split(); done = {json.loads(l)["problem"] for l in open(O)} if O.exists() else set()
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_") and k != "PYTHONPATH"}; env["OPENBLAS_NUM_THREADS"] = "1"; K = ("status", "nodes", "obj", "bound")
def f(p, v):
    r = subprocess.run([sys.executable, __file__, str(V / v), str(V / f"q1/{p}.mps" if q == "q1" else C / f"{p}.mps"), "x"], cwd="/", env=env, capture_output=True, text=True)
    try: return json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1])
    except IndexError: return dict(status="crash", nodes=None, obj=None, bound=r.stderr[-200:])
def go(p):
    x, y = f(p, a), f(p, b); same = all(x[k] == y[k] for k in K); tl = "time_limit" in (x["status"], y["status"]); d = dict(problem=p, same=same, tl=tl, a={k: x[k] for k in K}, b={k: y[k] for k in K})
    if not same and not tl: z = f(p, a); d["again_same"] = all(x[k] == z[k] for k in K)
    open(O, "a").write(json.dumps(d) + "\n"); print(p, "決められない" if tl else "同じ" if same else f"変わる 前の版の再現 {d['again_same']} {d['a']} {d['b']}", flush=True)
with ThreadPoolExecutor(int(n)) as E: list(E.map(go, [p for p in P if p not in done]))
