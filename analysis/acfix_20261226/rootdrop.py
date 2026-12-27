"""再スタートの後の根のカットの下界が、前の根の下界より低いまま終わった走を数える (HEAD5 の問い、2026-12-27)。
python3 rootdrop.py ログ.gz ... > rootdrop.jsonl
外側の「cut loop done ... obj a -> b」と「restart N (」を順に読む。再スタートごとに、直前の根の最後の b (前) と、次の再スタート
か終わりまでの最後の b (後) を並べる。根の LP の値 a からの伸び |b - a| も出す。向き (最小化) はログの値のまま (当方のログは最小化の向き)。"""
import gzip, json, re, sys
CL = re.compile(r"^MIP: cut loop done: .*obj (\S+) -> (\S+)"); RS = re.compile(r"^MIP: restart (\d+) \(")
for f in sys.argv[1:]:
    segs = [[]]
    try:
        for l in gzip.open(f, "rt", errors="replace"):
            if l.startswith("MIP: cut loop done"):
                m = CL.match(l)
                if m: segs[-1].append((float(m[1]), float(m[2])))
            elif l.startswith("MIP: restart ") and RS.match(l): segs.append([])
    except (EOFError, OSError): pass
    out = []
    prev = None
    for i, s in enumerate(segs):
        if not s: continue
        if prev is not None: out.append({"k": i, "a0": prev[0], "b0": prev[1], "a1": s[0][0], "b1": s[-1][1]})
        prev = (s[0][0], s[-1][1])
    print(json.dumps({"log": f, "restarts": len(segs) - 1, "pairs": out}), flush=True)
