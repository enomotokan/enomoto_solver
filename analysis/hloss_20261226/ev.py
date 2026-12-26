"""負けの問題の中身: python ev.py。最適値 (HiGHS の値、無ければ MIPLIB の値) に対する最初の解・1% 以内・最適の時刻、根の終わりの差 (|最適 − 界|/max(1,|最適|))、最後の差。
当方の時刻は求解ごとの時計 (再スタート・入れ子の外側で 0 に戻る) に、結果の incumbents (あれば) を優先して使う。"""
import gzip, json, re
OPT = {"nexp-150-20-8-5": 231.0, "supportcase33": -345.0, "satellites2-60-fs": -19.0, "fast0507": 174.0}
R = {(r["problem"], r["solver"]): r["result"] for r in map(json.loads, open("res.jsonl"))}
g = lambda b, o: "—" if b is None or abs(b) > 1e19 else f"{abs(o - b) / max(1, abs(o)):.1e}"
rows = []
print("| 問題 | 当方 最初の解 | 1% 内 | 最適 | 根の差 | 最後の差 | HiGHS 最初の解 | 1% 内 | 最適 | 根の差 | 最後の差 |\n|" + "---|" * 11)
for p in json.load(open("list.json")):
    a, h = R[p, "ours"], R[p, "highs"]; o = OPT.get(p, h["objective"])
    A = gzip.open(f"logs/a_{p}_s1_ours.log.gz", "rt", errors="replace").read(); H = gzip.open(f"logs/a_{p}_s1_highs.log.gz", "rt", errors="replace").read()
    inc = a.get("incumbents") or []
    E = [(float(t), float(v)) for t, v in inc] if inc and isinstance(inc[0], (list, tuple)) else [(float(m[2]), float(m[1])) for m in re.finditer(r"^MIP: new incumbent (\S+) at node \d+ \(([\d.]+)s\) \[tree", A, re.M)]
    F = []; rb = None
    for l in H.splitlines():
        m = re.match(r"^ *([A-Za-z] )? *(\d+) +(\d+) +(\d+) +[\d.]+% +(\S+) +(\S+) .* ([\d.]+)s$", l)
        if m:
            if m[2] == "0": rb = float(m[5])
            if m[6] != "inf": F.append((float(m[7]), float(m[6])))
    def T(E):
        d = lambda v: abs(v - o) / max(1, abs(o)); q = lambda tol: next((f"{t:.1f}" for t, v in E if d(v) <= tol), "—")
        return f"{E[0][0]:.1f} | {q(1e-2)} | {q(1e-6)}" if E else "— | — | —"
    print(f"| {p} | {T(E)} | {g(a.get('root_bound'), o)} | {g(a['bound'], o)} | {T(F)} | {g(rb, o)} | {g(h['bound'], o)} |")
