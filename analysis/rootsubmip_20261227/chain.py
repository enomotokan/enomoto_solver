"""HiGHS の診断ログ (SUBDIAG) から、外側に解を届けたサブ MIP の入れ子を表にする: python3 chain.py logs/hdiag_*.txt.gz
深さ 1 のサブ MIP ごとに、近傍・親の下界・固定率・大きさ・ノード・秒と、中の入れ子 (近傍:自由な整数列:その段の最初の解の出所) を並べる"""
import gzip, re, sys
g = lambda l, k: re.search(rf"\b{k} (\S+)", l).group(1)
for f in sys.argv[1:]:
    print("##", f); B = {}; first = {}; st = []; row = None; inner = []
    for l in gzip.open(f, "rt", errors="replace"):
        if not l.startswith("SUBDIAG"): continue
        d = int(g(l, "depth"))
        if " begin " in l:
            b = dict(id=g(l, "id"), kind=g(l, "kind"), t=g(l, "t"), rows=g(l, "rows"), cols=g(l, "cols"), ni=g(l, "int"), free=g(l, "free"), rate=g(l, "rate"), lb=float(g(l, "parentlb")) + float(g(l, "offset")), up=g(l, "upper"), src=None)
            B[d] = b
            if d == 1: inner = []
            else: inner.append((d, b))
        elif " sol " in l and d in B and B[d]["src"] is None:
            B[d]["src"] = re.search(r"\((.)\)", l).group(1) + "@" + g(l, "nodes")
        elif " end " in l and d == 1:
            b = B[1]; pr = re.search(r"presolved (\d+) x (\d+)", l)
            print(f"{b['kind']} t={float(b['t']):.0f} 下界={b['lb']:.8g} 上限={'あり' if b['up'] != 'inf' else 'なし'} 固定率={float(b['rate']):.2f} 自由な整数 {b['free']}/{b['ni']} 列 {b['cols']}->{pr.group(2)} 行 {b['rows']}->{pr.group(1)} ノード {g(l,'nodes')} LP反復 {g(l,'lpiters')} 秒 {g(l,'secs')} 状態 {g(l,'status')} 値 {g(l,'obj')} この段の最初の解 {b['src']}")
            for dd, x in inner[:12]: print("   " + "  " * dd + f"深さ{dd} {x['kind']} 自由な整数 {x['free']}/{x['ni']} 最初の解 {x['src']}")
            B = {}
