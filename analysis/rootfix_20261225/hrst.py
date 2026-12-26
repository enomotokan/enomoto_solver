"""HiGHS のログから、根・木の再スタートと、そのときの固定の割合・解・下界を拾う。python3 hrst.py ログ..."""
import gzip, re, sys
from pathlib import Path
def rd(f): return (gzip.open(f, "rt", errors="replace") if f.endswith(".gz") else open(f, errors="replace")).read()
def num(s):
    try: return float(s)
    except ValueError: return None
def parse(f):
    """再スタートごとの辞書の並びと、全体の情報"""
    ev, last, seg, info = [], None, None, {}
    L = rd(f).splitlines()
    for l in L:
        m = re.search(r"Thread count.*using up to (\d+)", l)
        if m: info["workers"] = int(m[1])
        m = re.match(r"^ (.)? *(\d+) +(\d+) +(\d+) +([\d.]+)% +(\S+) +(\S+) +(\S+) +(\d+) +(\d+) +(\d+) +(\d+)k? +([\d.]+)s", l) or None
        if m:
            row = dict(src=m[1], proc=int(m[2]), expl=float(m[5]), lb=num(m[6]), ub=num(m[7]), t=float(m[13]))
            if seg is not None and row["expl"] == seg["e0"] if seg else False: pass
            last = row
            if ev and row["proc"] == ev[-1]["proc"]: ev[-1]["lb_after"] = row["lb"]   # 再スタートの後、木に入る前の最後の下界
            if row["proc"] == 0: info["root_lb"] = row["lb"]; info["root_ub"] = row["ub"]; info["root_t"] = row["t"]
            info.setdefault("lp0", row["lb"]) if row["lb"] and row["t"] and "seen" in info else info.__setitem__("seen", 1)
            info["last"] = row
        m = re.search(r"([\d.]+)% inactive integer columns, restarting", l)
        if m and last: ev.append(dict(kind="根", pct=float(m[1]), **{k: last[k] for k in ("proc", "lb", "ub", "t")}))
        if "Restarting search from the root node" in l and last: ev.append(dict(kind="木", pct=None, **{k: last[k] for k in ("proc", "lb", "ub", "t")}))
        m = re.search(r"Model after restart has (\d+) rows, (\d+) cols \((\d+) bin., (\d+) int", l)
        if m and ev: ev[-1]["cols"] = int(m[2]); ev[-1]["ints"] = int(m[3]) + int(m[4])
        m = re.match(r"^ +(\d+) cols \((\d+) binary, (\d+) integer", l)
        if m and "ints0" not in info: info["ints0"] = int(m[2]) + int(m[3]); info["cols0"] = int(m[1])
        m = re.match(r"^  (Status|Primal bound|Dual bound) +(\S+)", l)
        if m: info[m[1]] = m[2]
        m = re.match(r"^  Timing +([\d.]+)", l)
        if m: info["T"] = float(m[1])
    return ev, info
if __name__ == "__main__":
    for f in sys.argv[1:]:
        ev, i = parse(f); print("##", f, {k: v for k, v in i.items() if k not in ("seen", "last")})
        for e in ev[:8]: print("   ", e)
