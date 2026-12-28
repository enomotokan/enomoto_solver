"""本体の根の 6 問の表: python3 main6tab.py  (HiGHS は最初の根の分離の最後の周の LP 値、当方は最初のカットのループの後の値と最後の全体の下界)"""
import gzip, re, json
for p in "b1c1s1 dws008-01 cost266-UUE rmatr200-p5 map10 map16715-04".split():
    for f in ("q0", "q1", "q2"):
        out = []
        for t in ("def", "vbimpl", "highs"):
            T = gzip.open(f"logs_m/{p}_{f}_{t}.log.gz", "rt", errors="replace").read()
            if t == "highs":
                r = re.findall(r"HSEP round: obj (\S+) -> (\S+) pool", T); h = re.search(r"HDIAG status (\S+) obj (\S+) bound (\S+) nodes (\S+) time (\S+)", T)
                out.append(f"highs LP {float(r[0][0]):.6g} 1周 {float(r[0][1]):.6g} 5周 {float(r[min(4,len(r)-1)][1]):.6g} {len(r)}周 {float(r[-1][1]):.6g} 下界 {float(h[3]):.6g} {float(h[5]):.0f}s" if r and h else "highs -" + T[-80:].replace("\n", " "))
            else:
                r = re.findall(r"MIP: cut round \d+: \d+ cuts .*?obj (\S+) \(", T); d = re.findall(r"cut loop done: .*?obj (\S+) -> (\S+)", T); j = json.loads([l for l in T.splitlines() if l.startswith("{")][-1])
                out.append(f"{t} " + (f"LP {float(d[0][0]):.6g} " if d else "") + (f"1周 {float(r[0]):.6g} 5周 {float(r[min(4,len(r)-1)]):.6g} {len(r)}周 {float(r[-1]):.6g} " if r else "周なし ") + f"下界 {j.get('bound') or 0:.6g} {j['time']:.0f}s")
        print(p, f, *out, sep=" | ")
