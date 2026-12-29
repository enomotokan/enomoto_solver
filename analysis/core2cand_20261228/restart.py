"""再スタートで役の核が捨てられる損を、役のある走のログから数える: python3 restart.py ログ.gz ...
区間 = `CORE2: start` 〜 次の start。前の区間の終わりに核があり、下界が始めより上がっていたものを「核を持った後の再スタート」とする。
次の区間の役の下界が前の区間の終わりの下界に戻るまでの秒は、間引かれた途中の行 (1.1 倍ごと) と終わりの行から読むので、上に 1 割ほど粗い。
「木が上」は、次の区間の終わりに木の下界が前の核の下界をもう越えていたか (越えていれば核を移しても全体の下界は上がらない)。"""
import gzip, re, sys
F = r"(-?[\d.]+e-?\d+|-?inf)"
n = n2 = held = back = never = up = 0; secs = []
for f in sys.argv[1:]:
    seg = []; tree = None
    for l in gzip.open(f, "rt", errors="replace"):
        if "CORE2:" in l and (m := re.search(r"bound " + F + r" \(lb", l)):
            b = float(m[1]); c = int(re.search(r"cores (\d+)", l)[1]); t = float(re.search(r"\(?([\d.]+)s", l)[1])
            if "CORE2: start" in l:
                seg.append(dict(b0=b, pts=[], b=b, c=0, tree=float("-inf")))
            elif seg:
                s = seg[-1]; s["pts"].append((t, b)); s["b"] = b; s["c"] = c; s["end"] = t
                if m := re.search(r"tree " + F, l): s["tree"] = float(m[1])
        elif seg and "LBBOARD: " in l and (m := re.search(r"tree " + F, l)):
            seg[-1]["tree"] = float(m[1])
    if not seg: continue
    n += 1; n2 += len(seg) > 1
    out = []; h = False
    for a, z in zip(seg, seg[1:]):
        if a["c"] == 0 or a["b"] <= a["b0"]: continue
        h = True; r = next((t for t, b in z["pts"] if b >= a["b"] - 1e-6 * abs(a["b"])), None)
        o = z["tree"] >= a["b"]; up += o
        if r is None: never += 1
        else: back += 1; secs.append(r)
        out.append(f"核 {a['c']} 下界 {a['b']:.6g} → 核 {z['c']} 下界 {z['b']:.6g} (区間 {z.get('end', 0):.0f} 秒, 戻り {'なし' if r is None else f'{r:.1f} 秒'}, 木 {z['tree']:.6g}{' 木が上' if o else ''})")
    held += h
    if out: print(f.split("/")[-1].replace(".log.gz", ""), " | ".join(out))
print(f"役のある走 {n}、再スタートあり {n2}、核を持った後の再スタートあり {held} 走 ({back + never} 回: 戻った {back}、戻らない {never}、木が上 {up})、戻りの秒 {sorted(round(s, 1) for s in secs)}")
