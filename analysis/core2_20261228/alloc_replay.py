"""役を早く休ませる決まりの机上の確かめ: ログの (経過, 使った秒, 木の下界, 役の下界) の列に「木の下界に届くまでの見積もり > 残り なら休む」を当てる。
見積もりは 2 通り: 直線 = 今までの後ろ半分 (使った秒) の伸びのまま、対数 = dwbound の forecast と同じ (隙間 (木 − 役) ではなく 上限までの隙間 log が縮む速さ)。
python alloc_replay.py ログ.gz ... : 役が木を下回る時点ごとに、休むと言った最初の時点と、実際に木を越えた時点"""
import gzip, math, re, sys
R = re.compile(r"CORE2: ([\d.]+)s used ([\d.]+)s? .*?rests (\d+) tree (\S+) bound (\S+) ")
f = lambda s: -math.inf if s == "-inf" else float(s)
for p in sys.argv[1:]:
    txt = gzip.open(p, "rt", errors="replace").read().splitlines(); T = []; run = 0
    P = [f(m.group(1)) for l in txt if (m := re.search(r"against the prune limit (\S+)", l))]
    na = sum("CORE2: not applicable" in l for l in txt); st = sum("CORE2: start" in l for l in txt)
    for l in txt:
        if "CORE2: start" in l: T = [] if len(T) < 40 else T
        if m := R.search(l): T.append((float(m[1]), float(m[2]), f(m[4]), f(m[5])))
    name = p.split("/")[-1].replace("_t4_600.log.gz", "")
    if not T: print(f"{name}: 役は動かず (対象外 {na} 回)"); continue
    tr = [t for t in T if t[2] > -1e299]; cross = next((t for t in tr if t[3] > t[2]), None)
    below = [t for t in tr if t[3] < t[2]]; nx = [None, None]; cnt = [0, 0]
    for t in below:
        h = [q for q in T if q[1] <= t[1] / 2] or T[:1]; q = h[-1]; left = 600 - t[0]; r = (t[3] - q[3]) / max(t[1] - q[1], 1e-9)
        need = (t[2] - t[3]) / r if r > 0 else math.inf
        # 下界が打ち切り値に向かって log で縮むとした形: 打ち切り値の代わりに、木の下界 + 始めの隙間の 1 割 を遠い端とする
        U = t[2] + 0.1 * abs(t[2] - T[0][3]); a, b = U - q[3], U - t[3]; rl = (math.log(a) - math.log(b)) / max(t[1] - q[1], 1e-9) if b > 0 else 0
        nl = math.log(b / (U - t[2])) / rl if rl > 0 and b > U - t[2] else math.inf
        for i, n in enumerate((need, nl)):
            if n > left: cnt[i] += 1; nx[i] = nx[i] or t
    s = lambda t: "なし" if t is None else f"{t[0]:.1f}秒 (使った {t[1]:.1f}、役 {t[3]:.5g} 木 {t[2]:.5g})"
    print(f"{name}: 使った {T[-1][1]:.0f}/{T[-1][0]:.0f}秒 | 木を越えた {s(cross)} | 木より下の時点 {len(below)}\n    直線で休む最初 {s(nx[0])} ({cnt[0]} 回) | 対数 {s(nx[1])} ({cnt[1]} 回)")
