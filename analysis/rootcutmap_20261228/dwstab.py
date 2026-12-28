"""dws008-01 の根の表: python3 dwstab.py  (HiGHS は最後の根の分離の値、当方はカットのループの後)"""
import gzip, re
for t in "h-x h-t h-p h-m h-i h-c def tight mix slack0 vbrow vbboth ibraw vbtight".split():
    o = []
    for f in ("q0", "q1", "q2"):
        T = gzip.open(f"logs_d/{f}_{t}.log.gz", "rt", errors="replace").read()
        r = [float(x) for x in (re.findall(r"HSEP round: obj \S+ -> (\S+) pool", T) if t[:2] == "h-" else re.findall(r"MIP: cut round \d+: \d+ cuts .*?obj (\S+) \(", T))]
        o.append(f"{r[4]:.0f} {r[19] if len(r)>19 else r[-1]:.0f} {r[-1]:.0f} ({len(r)})" if len(r) > 4 else "-")
    print(f"| {t} | " + " | ".join(o) + " |")
