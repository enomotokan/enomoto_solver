"""根のカットの止め方の案を、上限を全部外した腕 (st_a) のラウンドごとの下界と、既定の腕 (st_d) の木の伸びで机上に比べる (HEAD5 の依頼 12-24)。
python3 policy.py <ログの場所>
見積もり: 根を秒 tR でやめたら、終わりの g = g根(tR) − 木の伸び(300 − tR − 根の後の秒)。木の伸びは st_d の根の終わりからの g の減り (再スタートの分も含む)。
カットで根が強くなると木の伸びは普通は減るので、甘め (g が小さめ) の見積もり。確かめに、st_b・st_a の実際の止まり方で同じ見積もりを出し、測った値と並べる。
案:
 時   時間の上限だけ外す (= 時間で止まった問題は st_b、ほかは st_d の測った値。見積もりではない)
 動3  HiGHS の停滞 (目的が伸びず、かつならした動き < 1.01 × 前) が 3 回続いたら止める。ほかの上限なし (HiGHS と同じ)
 動c  同じ停滞の判定で、時間とラウンドの上限は既定のまま (停滞で止まった問題だけが変わる)
 交   根と木を交互に倍で回す: 根は残り時間の半分まで (実際は番の切れ目で 1/3〜1/2。ここは 1/2)、木は残り。"""
import json, math, re, sys
from pathlib import Path
from logparse import _open
from rate import read, solu
MV = re.compile(r"CUTMOVE round (\d+) obj (\S+) .* smooth (\S+) prev (\S+)")
_g = lambda opt, b: abs(opt - b) / max(1.0, abs(opt))
T = 300.0


def bestlb(f, opt0, opt):
    """全部の経過の行の (求解の始めからの秒, これまでの g の最小)。再スタートの後の秒は outer から足す"""
    out = []; base = 0.0; best = math.inf
    for l in _open(f):
        if m := re.match(r"TRSTAT: tree start outer (\S+) solve (\S+)", l): base = float(m[1]) - float(m[2])
        elif m := re.match(r"MIP:\s+(\d+\.\d+)s nodes\s+\d+ open\s+\d+ lb (\S+)", l):
            if "inf" not in m[2]: best = min(best, abs(opt0 - float(m[2])) / max(1.0, abs(opt))); out.append((base + float(m[1]), best))
    return out


def smooth(f):
    r = []
    for l in _open(f):
        if l.startswith("CUTSTOP") and r: break
        if m := MV.match(l): r.append((int(m[1]), float(m[2]), float(m[3]), float(m[4])))
    return r


def main(dn):
    dn = Path(dn); rows = []
    for fa in sorted(dn.glob("st_a_*_ours.log.gz")):
        p = fa.name[5:-len("_ours.log.gz")]; fd, fb = (dn / f"{t}_{p}_ours.log.gz" for t in ("st_d", "st_b")); opt = float(solu[p]["value"])
        g = lambda b: _g(opt, b); a, d, b = read(fa), read(fd), read(fb); sg = (d["cs"] or {}).get("sense", 1)
        gend = lambda x: g(float(x["res"]["bound"])) if x["res"].get("bound") is not None else math.nan
        dt = lambda x: x["cs"]["t"] - x["cs"]["t_loop"] if x["cs"] else 0.0
        # 目的の定数: 結果の bound (元の目的) と最後の経過の行の lb (前処理後の目的) の差。0.5 |最適値| を超える時だけ (uccase9)
        ll = [float(m[1]) for l in _open(fd) if (m := re.match(r"MIP:.*nodes\s+\d+ open\s+\d+ lb (-?[\d.]+e[+-]?\d+)", l))]
        off = float(d["res"]["bound"]) - ll[-1] if ll else 0.0
        if abs(off) <= 0.5 * max(1.0, abs(opt)): off = 0.0
        flip = lambda z: z + off
        cur = [(t, g(flip(z))) for _, z, t in a["rounds"]] + [(a["cs"]["t"], g(flip(a["cs"]["obj1"])))]
        best = math.inf; c2 = []
        for t, v in cur: best = min(best, v); c2.append((t, best))
        gr = lambda t: next((v for s, v in reversed(c2) if s <= t), c2[0][1])
        # 木の伸びの曲線 (st_d)
        tl = bestlb(fd, opt - off, opt); t0 = d["tstart"] or T; g0 = g(flip(d["cs"]["obj1"])); post = t0 - d["cs"]["t"]
        fin = gend(d); tl = [(t, max(v, fin)) for t, v in tl]  # 分枝の直後に一時的に高く出る lb を数えない (終わりの下界を超えない)
        def tree(s):
            if s <= 0: return 0.0
            if s >= T - t0 - 1: return max(0.0, g0 - fin)
            v = [x for t, x in tl if t - t0 <= s]; return max(0.0, g0 - v[-1]) if v else 0.0
        est = lambda tR: max(0.0, gr(tR) - tree(T - tR - post))
        # 控えめ: 根の伸びと木の伸びを足さず、良い方だけを取る (木は既定の木を残り時間だけ回したもの)
        low = lambda tR: min(gr(tR), g0 - tree(T - tR - post))
        # 動3
        sm = smooth(fa); first = sm[0][1]; prevo = first; st = 0; stop = None
        for k, z, s, pv in sm[1:]:
            st = st + 1 if (s < 1.01 * pv and (z - first <= (prevo - first) * 1.001 or z - prevo < 1e-10)) else 0; prevo = z
            if st >= 3: stop = k; break
        tt = {k: t for k, _, t in a["rounds"]}; tE = a["cs"]["t"]; t3 = tt.get(stop + 1, tE) if stop is not None else tE
        capd = d["cs"]["t"]; r25 = tt.get(d["cs"]["max_rounds"], tE); tcap = capd if d["cs"]["reason"] in ("time_cap", "phase2_time") else max(capd, 30.0)
        tc = min(t3, r25, tcap) if d["cs"]["reason"] in ("stall", "intobj_stall") else capd
        ts = a["rounds"][0][2]; tx = min(tE, ts + (T - ts) / 2)
        time = d["cs"]["reason"] in ("time_cap", "phase2_time")
        rows.append(dict(p=p, why=d["cs"]["reason"], d=gend(d), b=gend(b), a=gend(a), eb=est(b["cs"]["t"]), ea=est(tE), t=gend(b) if time else gend(d),
                         t3=t3, k3=stop, m3=est(t3), tc=tc, mc=est(tc) if abs(tc - capd) > 1 else gend(d), tx=tx, x=est(tx), l3=low(t3), lx=low(tx), off=off, ts=ts, capd=capd))
    F = lambda x: f"{x:.3g}"
    print("| 問題 | 既定の止まり方 (秒) | 測った g 既定 | 上限 1 つ外す 測/見 | 全部外す 測/見 | 時 | 動c (秒) | 動3 甘/控 (秒) | 交 甘/控 (根の秒) |\n|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        print(f"| {r['p']} | {r['why']} ({r['capd']:.0f}) | {F(r['d'])} | {F(r['b'])}/{F(r['eb'])} | {F(r['a'])}/{F(r['ea'])} | {F(r['t'])} | {F(r['mc'])} ({r['tc']:.0f}) | {F(r['m3'])}/{F(r['l3'])} ({r['t3']:.0f}) | {F(r['x'])}/{F(r['lx'])} ({r['tx']:.0f}) |")
    print()
    for k, nm in (("t", "時"), ("mc", "動c"), ("m3", "動3 甘"), ("l3", "動3 控"), ("x", "交 甘"), ("lx", "交 控"), ("b", "(測) 1 つ外す"), ("a", "(測) 全部外す")):
        w = [r["p"] for r in rows if r[k] < r["d"] - max(1e-6, .01 * r["d"])]; l = [r["p"] for r in rows if r[k] > r["d"] + max(1e-6, .01 * max(r["d"], r[k]))]
        print(f"{nm}: 良 {len(w)} {w} 悪 {len(l)} {l} 合計の変化 {sum(r[k] - r['d'] for r in rows):+.4f}")

    # 見積もりの確かめ: 測った腕 (1 つ外す・全部外す) で、既定より良い・悪いの向きが見積もりと合うか
    sgn = lambda x, d: 0 if abs(x - d) <= max(1e-6, .01 * max(x, d)) else (1 if x < d else -1)
    for m, e, nm in (("b", "eb", "1 つ外す"), ("a", "ea", "全部外す")):
        T2 = [(sgn(r[m], r["d"]), sgn(r[e], r["d"]), r["p"]) for r in rows]
        print(f"見積もりの向き ({nm}): 合う {sum(a == b for a, b, _ in T2)}/{len(T2)}、逆 {[p for a, b, p in T2 if a * b < 0]}、合計の変化 測 {sum(r[m] - r['d'] for r in rows):+.4f} 見 {sum(r[e] - r['d'] for r in rows):+.4f}")

if __name__ == "__main__": main(sys.argv[1])
