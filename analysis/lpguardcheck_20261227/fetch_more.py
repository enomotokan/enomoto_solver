"""実行不能の Netlib (netlib.org/lp/infeas) と Kennington (lp/data/kennington) を .netlib_cache/infeas・kenn に取って展開する。"""
import gzip, re, subprocess, sys, urllib.request
from pathlib import Path
R = Path(__file__).resolve().parents[2]; C = R / ".netlib_cache"
def get(u): return urllib.request.urlopen(u, timeout=120).read()
for d, u in (("infeas", "https://netlib.org/lp/infeas/"), ("kenn", "https://netlib.org/lp/data/kennington/")):
    (C / d).mkdir(exist_ok=True); (C / "raw" / d).mkdir(parents=True, exist_ok=True)
    names = sorted({h.split("/")[-1] for h in re.findall(r'href="([^"]+)"', get(u + "index.html").decode("latin-1"), re.I)})
    for n in names:
        if not re.fullmatch(r"[a-z0-9_.\-]+", n) or n in ("readme", "changes", "index.html", "index", "", "minos", "minos.gz", "kennington") or n.endswith((".html", ".c", ".f")): continue
        s = n.removesuffix(".gz").removesuffix(".Z"); o = C / d / f"{s}.mps"
        if o.exists(): continue
        try: b = get(u + n)
        except Exception as e: print(d, n, e); continue
        if n.endswith(".gz"): b = gzip.decompress(b)
        raw = C / "raw" / d / s; raw.write_bytes(b)
        p = subprocess.run([str(C / "emps"), str(raw)], capture_output=True)
        if p.returncode or b"ENDATA" not in p.stdout[-200:]: print(d, n, "展開できない", p.returncode, len(p.stdout)); continue
        o.write_bytes(p.stdout)
    print(d, len(list((C / d).glob("*.mps"))))
