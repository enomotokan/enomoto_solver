"""DWBOUND が木に渡した下界 (`DWBOUND: lower bound … found`) が、どれも真の最適値を越えていないかの確かめ (最小化に直した値で)。
python3 lbchk.py fuzz fuzz_dw.py の標準エラー...
python3 lbchk.py mid 結果.jsonl ログの置き場 (midfuzz の run.py を MF_KEEPLOG 付きで流したもの)
出力: 渡した問題の数・渡した下界の数・越えた数・最適値に届いた (差 1e-6 以内の) 問題の数。届いた問題があれば、値の空間が合っている裏付けになる。"""
import json, re, sys
LB = re.compile(r"DWBOUND: lower bound (\S+)"); n = k = bad = hit = 0
def one(name, opt, v):
    global n, k, bad, hit
    if not v: return
    n += 1; k += len(v); t = 1e-6 * max(1, abs(opt)); hit += max(v) >= opt - t
    if max(v) > opt + t: bad += 1; print("越えた", name, "最適", opt, "下界", max(v))
if sys.argv[1] == "fuzz":
    for f in sys.argv[2:]:
        opt, name, v = None, None, []
        for l in open(f, errors="replace"):
            if l.startswith("FUZZ seed"):
                if opt is not None: one(name, opt, v)
                opt, v, name = None, [], l.split()[2]
            elif l.startswith("FUZZ true"):
                q = l.split(); opt = float(q[4]) if q[3] == "Optimal" else None
            else: v += [float(x) for x in LB.findall(l)]
        if opt is not None: one(name, opt, v)
else:
    for r in map(json.loads, open(sys.argv[2])):
        if r["true"] is None: continue
        one(r["name"], r["true"], [float(x) for x in LB.findall(open(f"{sys.argv[3]}/{r['name']}_{r['th']}_{r['seed']}.log", errors="replace").read())])
print("渡した問題", n, "下界", k, "越えた", bad, "最適値に届いた", hit)
