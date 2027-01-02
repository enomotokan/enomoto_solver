"""行を足す場所の比べ: python3.13 place.py 作業所 秒 種,.. 問題... → place_<環境 HOST_TAG>.jsonl (4T・1 問ずつ。済みは飛ばす)
入力はどの腕も同じ「当方の前処理の後の問題」(ENOMOTO_MIP_CAPAGG_DUMP の .mps)。だから違いは行の足し方だけ。
 base = 何も足さない / cut = ENOMOTO_MIP_CAPAGG=am (カットとして) / row = am の行のうち根の終わりの LP に残っていた行を、初めから問題の行として持つ。
 cutd・rowd = 札 d (双対値が 0 の行を根の終わりで外す) をつけた同じ物。行は 1T・種 1 で 1 度だけ作る (作る秒は row の秒に入れない。`make` に書く)。表は `python3.13 place.py sum`。"""
import gzip, json, math, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; R = D.parents[1]; F = D / f"place_{os.environ.get('HOST_TAG', '1')}.jsonl"; ARMS = ("base", "cut", "cutd", "row", "rowd"); rows = [json.loads(l) for f in (sorted(D.glob("place_*.jsonl")) if sys.argv[1] == "sum" else [F] if F.exists() else []) for l in open(f)]
if sys.argv[1] == "sum":
    X = {(r["p"], r["seed"], r["arm"]): r for r in rows}
    def t(r):
        if r is None: return "-"
        if r["st"] == "optimal": return f"{r['sec']:.1f}"
        return f"切れ {r['obj']:.6g}/{r['bound']:.6g}" if r["obj"] is not None and r["bound"] is not None else str(r["st"])
    print("| 問題 | 種 | 足した行 (row / rowd) | " + " | ".join(ARMS) + " | 作る秒 |\n|" + "---|" * (len(ARMS) + 4))
    for p, s in sorted({k[:2] for k in X}): q = [X.get((p, s, a)) for a in ARMS]; print(f"| {p} | {s} | {" / ".join(map(str, next(r['nr'] for r in q if r).values()))} | " + " | ".join(map(t, q)) + f" | {" / ".join(map(str, next(r['make'] for r in q if r).values()))} |")
    sys.exit()
W, TL, S, P = Path(sys.argv[1]), sys.argv[2], list(map(int, sys.argv[3].split(","))), sys.argv[4:]; T = W / "place"; T.mkdir(exist_ok=True)
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1")
def run(f, tl, th, **e): return subprocess.run(["python3.13", str(R / "analysis/rel240g_20261228/worker.py"), "ours", str(f), str(tl), str(th), "1e-4"], env=env0 | e, capture_output=True, text=True, errors="replace", timeout=float(tl) + 120)
def merge(a, b, out):
    """a.mps に b の行 (Σ ≤ 右辺) を足す。列の並びは変えない"""
    L = open(a).read().splitlines(); add = []; rhs = []; col = {}
    for i, l in enumerate(open(b)):
        w = l.split(); add.append(f" L Z{i}"); rhs.append(f"    RHS Z{i} {w[0]}")
        for t in w[1:]: j, v = t.split(":"); col.setdefault("C" + j, []).append(f"    C{j} Z{i} {v}")
    o = []; sec = None; cur = None
    def flush():
        nonlocal cur
        if cur: o.extend(col.pop(cur, [])); cur = None
    for l in L:
        if l[:1] not in " \t" and l:
            flush(); n = l.split()[0]
            if n == "COLUMNS": o.extend(add)
            o.append(l); sec = n
            if n == "RHS": o.extend(rhs)
            continue
        if sec == "COLUMNS":
            c = l.split()[0]
            if c != cur: flush(); cur = None if "'MARKER'" in l else c
        o.append(l)
    assert not col and sec == "ENDATA", (list(col)[:3], sec); open(out, "w").write("\n".join(o) + "\n"); return len(add)
M = Path(subprocess.check_output(["git", "rev-parse", "--absolute-git-dir"], cwd=R, text=True).strip()) / "measuring"; done = {(r["p"], r["seed"], r["arm"], r["tl"]) for r in rows}
M.write_text(f"pid {os.getpid()}\nwhat formgen place.py\n")
try:
    for p in P:
        f = T / p; nr = {}; mk = {}; bad = False
        for v, let in (("row", "am"), ("rowd", "amd")):
            g = T / f"{p}.{v}.mps"; h = T / f"{p}_{v}"; t = time.time()
            if not g.exists():
                q = run(W / f"mps/{p}.mps.gz", 120, 1, ENOMOTO_MIP_CAPAGG=let, ENOMOTO_MIP_CAPAGG_DUMP=str(h), ENOMOTO_MIP_FORMSTAGE="x", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1")
                if not Path(f"{h}.rows").exists(): print(p, v, "行の書き出しなし", [l for l in q.stderr.splitlines() if "CAPAGG" in l or "panic" in l][-2:], q.stdout[-200:], flush=True); bad = True; break
                n = merge(f"{h}.mps", f"{h}.rows", g); (T / f"{p}.{v}.n").write_text(f"{n} {time.time() - t:.1f}"); os.replace(f"{h}.mps", f"{f}.mps")
            a, c = (T / f"{p}.{v}.n").read_text().split(); nr[v] = int(a); mk[v] = float(c)
        if bad: continue
        for s in S:
            for a in ARMS if s % 2 else ARMS[::-1]:
                if (p, s, a, TL) in done: continue
                try: o = run(T / f"{p}.{a}.mps" if a in nr else f"{f}.mps", TL, 4, ENOMOTO_T_MIP_SEED=str(s), **(dict(ENOMOTO_MIP_CAPAGG=dict(cut="am", cutd="amd")[a]) if a[:3] == "cut" else {})); r = json.loads([l for l in o.stdout.splitlines() if l.startswith("{")][-1])
                except (subprocess.TimeoutExpired, IndexError) as e: r = dict(status=type(e).__name__)
                q = dict(p=p, seed=s, arm=a, tl=TL, nr=nr, make=mk, st=r.get("status"), obj=r.get("objective"), bound=r.get("bound"), sec=r.get("time"), nodes=r.get("nodes")); open(F, "a").write(json.dumps(q, ensure_ascii=False) + "\n"); print(p, s, a, nr.get(a, ""), q["st"], q["obj"], q["bound"], q["sec"], q["nodes"], flush=True)
finally: M.unlink(missing_ok=True)
