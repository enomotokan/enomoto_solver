"""当たりの表: python3 tab.py <one の場所> <pre の場所> — 計数器 (*.cnt) と LP (*.lp) をまとめる。最適値は solu と既知の表"""
import glob, json, sys
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[1]; S, PR = Path(sys.argv[1]), Path(sys.argv[2])
H = set(json.load(open(D / "hold100.json"))["sel"]); sol = {**json.load(open(W / "analysis/coll2017_20261219/solu.json")), **json.load(open(W / "analysis/rel240g_20261228/solu.json"))}
d = {(r := json.loads(l))["p"]: r for l in open(PR / "dump.jsonl")}; C = {}; L = {}
for f in glob.glob(str(S / "*.cnt")):
    t = open(f).read().strip(); r = json.loads(t) if t else None
    if r: C[r["p"]] = r
for f in glob.glob(str(S / "*.lp")):
    t = open(f).read().strip()
    if t: r = json.loads(t); L[r["p"]] = r
n = lambda p: "新" if p in H else "256"
print("数えた", len(C), "うち新しい 100 問", sum(p in H for p in C), "書き出せない", [p for p in d if not d[p]["ok"] and not d[p]["res"]])
print("\n-- 列を消す (VUBAGG → DUALAGG): [y で決まる, うち 0-1 でない, 定数, 錠 2 本以上, 費用あり]")
for p, r in sorted(C.items(), key=lambda x: -sum(x[1]["dualagg"][i] for i in (0, 2)) / max(1, x[1]["n"])):
    if r["dualagg"][0] + r["dualagg"][2]: print(f"{p:32s} {n(p):4s} n {r['n']:7d} 今 {r['vubagg']} 緩 {r['dualagg']} {100*(r['dualagg'][0]+r['dualagg'][2])/r['n']:.1f}%  LP {L.get(p,{}).get('lp')} → {L.get(p,{}).get('V')}")
def neg(p):
    for i, l in enumerate(open(W / ".miplib_cache" / f"{p}.mps", errors="replace")):
        if l.startswith("COLUMNS") or i > 50: return False
        if l.split()[-1:] and l.split()[-1].upper() in ("MAX", "MAXIMIZE"): return True
def gap(p, a, b):
    o = sol.get(p, {}).get("value"); 
    if o is None or not isinstance(a, float) or not isinstance(b, float): return None
    if neg(p): o = -o
    return None if abs(o - a) < 1e-9 * (1 + abs(o)) else 100 * (b - a) / (o - a)
for k, base, t in (("M", "L", "IBAGG の緩め (L = 今の組を足した LP、M = 緩めた組も)"), ("C", "lp", "費用のある列の試し固定 [整数, 連続, 締めの費用]")):
    print("\n--", t)
    for p, r in sorted(L.items()):
        a, b = r.get(base, r["lp"]), r.get(k)
        if k == "M" and a is None: a = r["lp"]
        if b is None and k == "C": continue
        if isinstance(b, float) and isinstance(a, float) and abs(b - a) <= 1e-6 * (1 + abs(a)) and k == "M": continue
        if b is None: continue
        g = gap(p, a, b); print(f"{p:32s} {n(p):4s} LP {r['lp']} 前 {a} 後 {b} 閉じた% {g if g is None else round(g,2)} {C[p]['cost'] if k=='C' else (C[p]['ibagg'], r.get('kL'), r.get('kM'))}")
print("\n-- 行の列挙 [0-1 だけ 行・締め, 小さい整数 行・締め, 連続まじり 行・締め]")
for p, r in sorted(C.items()):
    e = r["enum"]
    if e[3] + e[5]: print(f"{p:32s} {n(p):4s} {e} 整数列 {r['nint']} {100*(e[3]+e[5])/max(1,r['nint']):.2f}%")
print("\n-- 差の行 (PAIRROW) [組, 対, 1 本の行にない対]: 連続だけ → 0-1 でない列全部")
for p, r in sorted(C.items()):
    if r["pairall"][2] > r["pair"][2]: print(f"{p:32s} {n(p):4s} {r['pair']} → {r['pairall']}")
print("\n-- 平行な行 (シングルトンを除く)");  print([(p, n(p), r["par"], r["m"]) for p, r in sorted(C.items()) if r["par"][1] > r["par"][0]])
print("\n-- 順番の式の行 [同じ係数, 違う係数, 0〜1 の連続を文字とみなす]"); print([(p, n(p), r["mtz"]) for p, r in sorted(C.items()) if r["mtz"][1] + r["mtz"][2]])
