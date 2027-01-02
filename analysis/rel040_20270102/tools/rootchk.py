"""根の LP の値と、前処理なしの解き直しを版ごとに比べる (1T): rootchk.py <組=版,版...>... <並列> <秒>。組は p58 (元の並び)・r60・extra (supportcase20 だけ。後退の分かっている見本)。
1 走ずつ ENOMOTO_MIP_LOG で記録を取り、root_lp_value・root_bound・「without presolve」の行を残す。後ろの行は結果に響かない記録だけ。結果は /home/user/rel040/rootchk.jsonl、ログは rootlog/。
並列なので秒は見ない。秒の上限に当たる走では、前処理なしの解き直しはその秒までに起きた分だけが数えられる。集計は rootchk.py tab"""
import json, os, re, subprocess, sys; from concurrent.futures import ThreadPoolExecutor; from pathlib import Path
V = Path("/home/user/rel040"); H = Path(__file__).resolve().parents[1]; C = H.parents[1] / ".miplib_cache"; O = V / "rootchk.jsonl"; K = ("status", "objective", "best_bound", "nodes", "root_lp_value", "root_bound")
if sys.argv[1] == "one":
    sys.path.insert(0, sys.argv[2] + "/python"); from enomoto_solver import _core
    m = _core.PyModel(); m.read_mps(open(sys.argv[3]).read()); q = m.solve(None, False, float(sys.argv[4]), None, None, 1); print("RES " + json.dumps({k: q[k] for k in K})); sys.stdout.flush(); os._exit(0)
if sys.argv[1] == "tab":
    D = {}; [D.setdefault((r["set"], r["problem"]), {}).__setitem__(r["ver"], r) for r in map(json.loads, open(O))]; n = {}
    for (s, p), W in sorted(D.items()):
        b = W.get("B")
        for v, r in W.items():
            c = n.setdefault((s, v), [0, 0, 0]); c[0] += 1; c[1] += bool(r["nopre"]); w = None
            if b and v != "B" and None not in (r["root_lp_value"], b["root_lp_value"]): w = (r["root_lp_value"] - b["root_lp_value"]) * (-1 if r.get("max") else 1); c[2] += w < -1e-6 * max(1, abs(b["root_lp_value"]))
            if r["nopre"] or r["status"] == "crash" or w is not None and abs(w) > 1e-6 * max(1, abs(b["root_lp_value"])): print(s, p, v, r["status"], "根の LP", r["root_lp_value"], "B", b and b["root_lp_value"], "弱い" if w and w < 0 else "強い" if w else "", "解き直し:", r["nopre"])
    print("組・版: [走, 解き直しのあった走, 根の LP が B より弱い走]", n); sys.exit()
*S, n, tl = sys.argv[1:]; (V / "rootlog").mkdir(exist_ok=True); done = {tuple(json.loads(l)[k] for k in ("set", "problem", "ver")) for l in open(O)} if O.exists() else set()
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_") and k != "PYTHONPATH"}; env.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1")
J = [(s.split("=")[0], p, v) for s in S for p in (["supportcase20"] if s.startswith("extra") else (H / (s.split("=")[0] + ".txt")).read_text().split()) for v in s.split("=")[1].split(",")]
def go(j):
    s, p, v = j; L = V / f"rootlog/{s}_{p}_{v}.log"; r = subprocess.run([sys.executable, __file__, "one", str(V / v), str(C / f"{p}.mps"), tl], cwd="/", env=env, stdout=subprocess.PIPE, stderr=open(L, "w"), text=True); q = [l for l in r.stdout.splitlines() if l.startswith("RES ")]
    d = json.loads(q[-1][4:]) if q else dict.fromkeys(K, None) | dict(status="crash"); nop = [l[:110].strip() for l in open(L, errors="replace") if "without presolve" in l]; d.update(set=s, problem=p, ver=v, nopre=nop, max=bool(re.search(r"(?im)^\s*(OBJSENSE\s+)?MAX", open(C / f"{p}.mps").read(4000)))); open(O, "a").write(json.dumps(d) + "\n")
with ThreadPoolExecutor(int(n)) as E: list(E.map(go, [j for j in J if j not in done]))
