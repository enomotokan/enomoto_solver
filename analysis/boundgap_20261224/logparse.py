"""ログから時間ごとの下界・段の時刻・ノード数を読む。
HiGHS: 表の BestBound (大域の下界) と Time。当方: `MIP: <秒>s nodes .. open .. lb ..` の行 (1T では木の大域の下界) と根のカットの行。
HiGHS の最大化の問題は表の値が元の向き、当方のログは最小化に直した向きなので、呼ぶ側で向きをそろえる。"""
import gzip, re, math

NUM = r"[-+]?(?:\d+\.?\d*(?:[eE][-+]?\d+)?|inf)"
_t = re.compile(r"(\d+(?:\.\d+)?)s\s*$")


def _open(p):
    return gzip.open(p, "rt", errors="replace") if str(p).endswith(".gz") else open(p, errors="replace")


def _n(s):
    m = re.fullmatch(r"([-+\d.eE]+)([kMG]?)", s)
    return float(m.group(1)) * {"": 1, "k": 1e3, "M": 1e6, "G": 1e9}[m.group(2)] if m else math.nan


def highs(p):
    """返り値: dict(pts=[(秒, 下界, 解, ノード)], root_end, restarts=[(秒, 行の番号)], ...)"""
    pts, rst, lpit = [], [], []
    d = {"presolved": None, "limit": None}
    last_t, state = 0.0, "root"
    for l in _open(p):
        if "Restarting search from the root node" in l:
            rst.append(last_t); continue
        m = re.match(r"\s*(\d+) rows$", l.rstrip())
        if m and d["presolved"] is None: d["rows"] = int(m.group(1))
        m = re.match(r"\s*(\d+) cols \(", l)
        if m and d["presolved"] is None and "rows" in d: d["presolved"] = (d["rows"], int(m.group(1)))
        m = _t.search(l)
        if not m or "%" not in l: continue
        t = float(m.group(1))
        body = l[:m.start()].rstrip()
        # 記号 (Src) を落とす
        body2 = re.sub(r"^\s*[A-Za-z]\s+", " ", body) if re.match(r"^\s*[A-Za-z]\s", body) else body
        f = body2.split()
        i = next((k for k, x in enumerate(f) if x.endswith("%")), None)
        if i is None or i < 3 or len(f) < i + 3: continue
        try:
            node = _n(f[0]); inq = _n(f[1]); lb = float(f[i + 1]); ub = float(f[i + 2])
        except ValueError:
            continue
        pts.append((t, lb, ub, node, inq)); lpit.append(_n(f[-1])); last_t = t
    d["pts"], d["restarts"], d["lpit"] = pts, rst, lpit
    r = [x for x in pts if x[3] == 0]
    if r:
        d["root_end_t"], d["root_end_lb"] = r[-1][0], r[-1][1]
    d["tree_t"] = next((x[0] for x in pts if x[3] > 0), None)
    return d


_o = re.compile(r"MIP:\s+(\d+\.\d+)s nodes\s+(\d+) open\s+(\d+) lb (\S+) ub (\S+)")


def ours(p):
    pts, rounds, rst = [], [], []
    d = {}
    for l in _open(p):
        m = _o.match(l)
        if m:
            f = lambda s: math.inf if s in ("inf", "none") else -math.inf if s == "-inf" else float(s)
            pts.append((float(m.group(1)), f(m.group(4)), f(m.group(5)), int(m.group(2)), int(m.group(3)))); continue
        m = re.match(r"MIP: root LP ([-\d.e+]+) \((\d+) iters", l)
        if m:
            d.setdefault("root_lps", []).append(float(m.group(1))); continue
        m = re.match(r"MIP: cut round (\d+): .*obj ([-\d.e+]+) \((\d+\.\d+)s\)", l)
        if m:
            rounds.append((float(m.group(3)), float(m.group(2)), int(m.group(1)))); continue
        if "tree start outer" in l:
            m = re.search(r"(\d+\.\d+)s", l)
            d.setdefault("tree_starts", []).append(l.strip()[:300])
        if l.startswith("MIP: node diag"): d["nodediag"] = l.strip()
    d["pts"], d["rounds"] = pts, rounds
    return d
