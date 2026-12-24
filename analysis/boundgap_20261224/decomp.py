"""問題ごとに、終わり (上限 T) の下界の差 D = g当(T) − gH(T) を足し算の恒等式で分ける (g = |最適値 − 下界| / max(1, |最適値|)、上は 1 で切らない)。
下界は曲線の累積の最大 B(t)。
  D = lp   (f) 根の LP の値の差 (前処理の後)
    + cut  (a) 根の LP から木の始まりまでの伸びの差。ただし片方が根を終えていないなら rt へ
    + rt   (b) 当方が根を終えずに T になった (木が始まらない) 問題の、根の LP から後の差の全部
    + rst  (e) 木が始まった後、再スタートの根 (再スタートの行から次に Proc が進むまで / 当方は次の木の始まりまで) での伸びの差
    + tree (c)(d) 木のノードでの伸びの差。tree はさらに ノードあたりの伸び (c)・1 秒あたりのノード数 (d)・木の秒 (b') の log の割合に割る
使い方: python decomp.py <ログの置き場> <札の頭> <札の頭 (HiGHS)> [T]"""
import gzip, json, math, re, sys
from pathlib import Path
import logparse as L
A = Path(__file__).resolve().parents[1]
solu = json.loads((A / "rel240c_20261204/solu.json").read_text())


def curve_ours(p, sign):
    """[(絶対の秒, 下界 (元の向き), 段, 累積のノード)]。段: lp・cut・tree・rlp (再スタートの後の根)"""
    off, base, nr, cur, treed = 0.0, 0, 0, 0, False
    ev, tstart, lbs = [], None, None
    for l in L._open(p):
        m = re.match(r"MIP: restart (\d+) \(.*\((\d+\.\d+)s\)\s*$", l)
        if m:
            off += float(m.group(2)); base += cur; cur = 0; nr += 1; rroot = True
            ev.append((off, None, "restart", base)); continue
        m = re.match(r"MIP: root LP ([-\d.e+]+) \((\d+) iters, (\d+\.\d+)s", l)
        if m and m.group(2) == "0": continue
        if m: ev.append((off + float(m.group(3)), sign * float(m.group(1)), "rlp" if treed else "cut" if nr else "lp", base)); continue
        m = re.match(r"MIP: cut round \d+: \d+ cuts .*obj ([-\d.e+]+) \((\d+\.\d+)s\)", l)
        if m: ev.append((off + float(m.group(2)), sign * float(m.group(1)), "rlp" if treed else "cut", base)); continue
        m = re.match(r"TRSTAT: tree start outer (\d+\.\d+) solve (\d+\.\d+)", l)
        if m:
            off = float(m.group(1)) - float(m.group(2)); treed = True
            if tstart is None: tstart = float(m.group(1))
            ev.append((float(m.group(1)), None, "treestart", base)); continue
        m = L._o.match(l)
        if m:
            cur = int(m.group(2)); v = m.group(4)
            v = None if v in ("inf", "-inf") else sign * float(v)
            ev.append((off + float(m.group(1)), v, "tree" if treed else "cut", base + cur))
    return ev, tstart, nr


def curve_highs(p):
    h = L.highs(p); ev, tstart, inr = [], None, False
    rst = list(h["restarts"]); lastnode = 0; k = 0; first = True
    # 再スタートの行は「直前の行の秒」で記されている
    pend = 0; seen = []
    i = 0
    rs = sorted(rst)
    rstnode = None
    for (t, lb, ub, node, inq), it in zip(h["pts"], h["lpit"]):
        if node > 0 and tstart is None and not (i < len(rs) and False): tstart = t
        if i < len(rs) and t >= rs[i] and inq == 0 and (node >= lastnode) and lastnode > 0 and node != lastnode or (i < len(rs) and t > rs[i]):
            i += 1; rstnode = node; inr = True
        if inr and node != rstnode: inr = False
        st = "rlp" if inr and tstart is not None else "tree" if tstart is not None else "lp" if first and abs(lb) < 1e29 and it > 0 else "cut"
        if st == "lp": first = False
        if not math.isfinite(lb) or (it == 0 and first): lb = None
        ev.append((t, lb, st, node)); lastnode = node
    return ev, tstart, len(rst), h


def split(ev, tstart, g, T):
    """各段の伸び (g の減り) を配る。"""
    out = dict(lp=None, cut=0.0, rst=0.0, tree=0.0); best = math.inf; nodes = 0
    end_root = None
    for t, lb, st, n in ev:
        if t > T + 5: break
        nodes = max(nodes, n)
        if lb is None: continue
        v = g(lb)
        if out["lp"] is None: out["lp"] = v; best = v; continue
        if st == "lp": out["lp"] = min(v, out["lp"]); best = min(best, v); continue
        # 木の始まりの最初の行 (HiGHS は 5 秒ごとの行なので少しの木を含む) は根のカットの分に入れる
        s = {"cut": "cut", "rlp": "rst", "tree": "tree"}[st]
        if st == "tree" and end_root is None: s = "cut"; end_root = t
        if v < best: out[s] += best - v; best = v
    out.update(end=best, nodes=nodes, troot=tstart if tstart is not None else T)
    return out


def one(prob, lo, lh, T=300, res=None):
    opt = solu[prob]["value"]; g = lambda b: abs(opt - b) / max(1.0, abs(opt))
    # 当方のログは最小化の向き。向きは結果の下界と最後の値から決める
    txt = L._open(lo).read()
    m = re.findall(r'"bound": (-?[\d][\d.e+-]*)', txt); fb = float(m[-1]) if m else None
    # 前処理で切り離した小さな部分の求解の行 (反復 0) は除いて、最後の下界で向きを見る
    rl = [float(x) for x, it in re.findall(r"MIP: root LP ([-\d.e+]+) \((\d+) iters", txt) if int(it) > 0]
    ll = [float(x) for x in re.findall(r" lb ([-\d.e+]+) ub", txt)]
    ref = (ll or rl or [None])[-1]
    fo = re.findall(r'"objective": (-?[\d][\d.e+-]*)', txt)
    # 向き: 暫定解があれば、結果の目的値 >= 下界なら最小化。なければ値の近さ
    tgt = fb if fb is not None and math.isfinite(fb) else opt
    if fo and fb is not None and float(fo[-1]) != fb: sign = 1 if float(fo[-1]) > fb else -1
    else: sign = -1 if ref is not None and abs(-ref - tgt) < abs(ref - tgt) else 1
    # 当方のログの値は目的の定数を含まないことがある (uccase9・uccase12)。最後の暫定解のログの値と結果の目的値の差を定数とする
    fo = re.findall(r'"objective": (-?[\d][\d.e+-]*)', txt); ul = [x for x in re.findall(r" lb \S+ ub (\S+) lp_iters", txt) if "inf" not in x]
    cst = 0.0
    if fo and ul and fb is not None and math.isfinite(fb):
        # 定数は結果の下界とログの最後の木の下界の差で決める (切り離した小さな部分の求解の行が先頭に混ざるので最後の値を使う)
        if ll: cst = fb - sign * ll[-1]
        if abs(cst) <= 0.02 * max(1.0, abs(fb)): cst = 0.0  # 刻みの切り上げなどの小さな差は定数と見ない
    if abs(cst) <= 1e-6 * max(1.0, abs(opt)): cst = 0.0
    eo, to, ro = curve_ours(lo, sign)
    eo = [(t, None if v is None else v + cst, st, n) for t, v, st, n in eo]; eh, th, rh, h = curve_highs(lh)
    # 当方の木の行の lb は、始めのノードの処理中などに一時的に高く出て後で下がることがある (sp98ar の 64 秒)。
    # 後の値 (同じ木の中) と結果の下界より高い値は、その時点の大域の下界と見ず、後の最小に下げる
    lim = math.inf if fb is None or not math.isfinite(fb) else g(fb)
    worst = lim if math.isfinite(lim) else 0.0; ne = []
    for t, v, st, n in reversed(eo):
        if st == "treestart": worst = lim if math.isfinite(lim) else 0.0
        if st == "tree" and v is not None:
            worst = max(worst, g(v))
            v = opt - math.copysign(worst * max(1.0, abs(opt)), opt - v) if g(v) < worst else v
        ne.append((t, v, st, n))
    eo = ne[::-1]
    # 出力の下界 (終わり) も曲線に足す
    if fb is not None and math.isfinite(fb): eo.append((T, fb, "tree" if to else "cut", 0))
    hb = re.findall(r'"bound": (-?[\d][\d.e+-]*)', L._open(lh).read())
    if hb: eh.append((T, float(hb[-1]), "tree" if th else "cut", 0))
    return dict(p=prob, o=split(eo, to, g, T), h=split(eh, th, g, T), ro=ro, rh=rh, fb=None if fb is None else g(fb), cst=cst)


def table(rows, T):
    tot = dict.fromkeys(("lp", "cut", "rt", "rst", "tree"), 0.0); cnt = {}; out = []
    for r in rows:
        o, h = r["o"], r["h"]
        if o["lp"] is None or h["lp"] is None: out.append((r, None)); cnt["根の LP 前"] = cnt.get("根の LP 前", 0) + 1; continue
        d = dict(lp=o["lp"] - h["lp"], cut=h["cut"] - o["cut"], rt=0.0, rst=h["rst"] - o["rst"], tree=h["tree"] - o["tree"])
        D = o["end"] - h["end"]
        if o["troot"] >= T and D > 0: d["rt"] = d["cut"] + d["rst"] + d["tree"]; d["cut"] = d["rst"] = d["tree"] = 0.0
        main = max(d, key=d.get); r["D"], r["d"], r["main"] = D, d, main; out.append((r, d))
    return out


if __name__ == "__main__":
    dirn, to, th = Path(sys.argv[1]), sys.argv[2], sys.argv[3]; T = float(sys.argv[4]) if len(sys.argv) > 4 else 300
    rows = []
    for f in sorted(dirn.glob(f"{to}*_ours.log.gz")):
        p = f.name[len(to):-len("_ours.log.gz")]; hf = dirn / f"{th}{p}_highs.log.gz"
        if p not in solu or solu[p].get("value") is None or not hf.exists(): continue
        try: rows.append(one(p, f, hf, T))
        except Exception as e: print("読めない", p, repr(e))
    F = lambda x: "  -  " if x is None else f"{x:.3g}"
    print("| 問題 | D | lp | cut | rt | rst | tree | 主 | g当 根LP/根終/T | gH 根LP/根終/T | 木の始まり s 当/H | ノード 当/H | 再始 当/H |")
    for r, d in sorted(table(rows, T), key=lambda x: -(x[0].get("D", 9))):
        o, h = r["o"], r["h"]
        e = lambda x: F(x["lp"] - x["cut"]) if x["lp"] is not None else "-"
        ds = " | ".join(f"{d[k] / r['D'] * 100:.0f}%" if abs(r["D"]) > 1e-12 else "-" for k in d) if d else "- | - | - | - | -"
        print(f"| {r['p']} | {F(r.get('D'))} | {ds} | {r.get('main', '根の LP 前')} | {F(o['lp'])}/{e(o)}/{F(o['end'])} | {F(h['lp'])}/{e(h)}/{F(h['end'])} | {o['troot']:.0f}/{h['troot']:.0f} | {o['nodes']}/{h['nodes']:.0f} | {r['ro']}/{r['rh']} |")
    json.dump([{k: v for k, v in r.items()} for r, _ in table(rows, T)], open("decomp.json", "w"), default=str)
