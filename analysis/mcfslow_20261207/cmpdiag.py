"""old (ENOMOTO_MIP_MCF_SKIPTRIED=0) と new (既定) の網の検出を、前処理の後の診断の行 (MCF REPAIR DIAG) で比べる: python cmpdiag.py
秒の部分 (base … repair …) を除いた行が同じかと、それぞれの秒 (検出 + 補い) を出す。"""
import re
from pathlib import Path
D = Path(__file__).resolve().parent
names = sorted({f.name.split("_t1_s1_")[0] + "|" + f.name.split("_t1_s1_")[1].split("_tl")[0] for f in (D / "logs").glob("*_t1_s1_oldd*_tl300.log")})
for k in names:
    p, t = k.split("|")
    r = []
    for tt in (t, t.replace("old", "new")):
        f = D / "logs" / f"{p}_t1_s1_{tt}_tl300.log"
        s = f.read_text() if f.exists() else ""
        m = re.search(r"MCF REPAIR DIAG: (.*) \| base ([0-9.]+)s repair ([0-9.]+)s", s)
        r.append((m.group(1), float(m.group(2)) + float(m.group(3))) if m else ("(none)", 0.0))
    print(f"{p:22s} {t:6s} {'同じ' if r[0][0] == r[1][0] else '違う'} 秒 {r[0][1]:.3f} -> {r[1][1]:.3f} | {r[0][0][:170]}")
    if r[0][0] != r[1][0]:
        print("    new:", r[1][0][:200])
