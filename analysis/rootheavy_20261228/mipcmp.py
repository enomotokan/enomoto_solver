"""xo/xt の 1T のログを、秒を伏せて頭から突き合わせる。python3 mipcmp.py [スレッド]"""
import glob, gzip, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent / "logs"; T = sys.argv[1] if len(sys.argv) > 1 else "1"
def rd(f):
    return [l.rstrip() for l in gzip.open(f, "rt", errors="replace")]
def nz(l):
    l = l[9:]; l = re.sub(r"\d+(\.\d+)?(e-?\d+)? ?(s\b|ms\b)", "#s", l); return re.sub(r"(?<![\w.])\d+\.\d+%?", "#", l) if "prof" in l or "time" in l else l
for f in sorted(D.glob(f"ab_xo_*_t{T}_s1.log.gz")):
    a, b = rd(f), rd(str(f).replace("ab_xo_", "ab_xt_")); n = min(len(a), len(b))
    k = next((i for i in range(n) if nz(a[i]) != nz(b[i])), n); nt = sum("push trial" in l for l in b)
    print(f.name[6:-17], "行", len(a), len(b), "同じ頭", k, "試しの行", nt)
    if k < n: print("   xo", a[k][:230]); print("   xt", b[k][:230])
