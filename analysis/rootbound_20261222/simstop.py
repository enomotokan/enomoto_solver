"""止め方の候補を、上限なしの腕 (`r`) のラウンドごとのログで机上に当てる: python3 simstop.py <ログ.gz> ...
各ラウンド k の (秒 t_k, 界 z_k) と、根の LP の値 z0・求解の始めからの秒 (ループの前の秒 T0 = 最初のラウンドの前) から:
- A: 平均の割合 (RBAL c の 1 版に近い): 直近のラウンドの伸び ÷ 秒 < (z_k − z0) ÷ (t_k) (求解の始めからの平均) で止める
- B: 倍の規則: ループの秒が、ループの前の秒 (前処理 + 根の LP) を越えたら止める
- C: 直近の半分の規則: 後ろ半分のラウンドの伸び ÷ 秒 < 前半分の伸び ÷ 秒 × (前半分の伸び ÷ 全体の伸び) ... (参考)
実際の止まり (r の腕) と、各規則で止まるラウンド・界・秒を並べる"""
import gzip, re, sys
from pathlib import Path
RD = re.compile(r"^MIP: cut round (\d+): \d+ cuts .* obj (\S+) \(([0-9.]+)s\)")
for f in sys.argv[1:]:
    obj = []; t = []; lp0 = None; tlp = None
    for l in gzip.open(f, "rt", errors="replace"):
        if lp0 is None:
            m = re.match(r"^MIP: root LP (\S+) \(\d+ iters, ([0-9.]+)s\)", l)
            if m: lp0 = float(m[1]); tlp = float(m[2]); continue
        m = RD.match(l)
        if m:
            if obj and int(m[1]) == 0: break
            obj.append(float(m[2])); t.append(float(m[3]))
        if l.startswith("MIP: cut loop done") and obj: break
    if not obj: continue
    n = len(obj); T0 = t[0] - (t[1] - t[0] if n > 1 else 0)
    def stopA():
        for k in range(1, n):
            g = obj[k] - obj[k - 1]; dt = max(t[k] - t[k - 1], 1e-9)
            avg = (obj[k] - lp0) / max(t[k], 1e-9)
            if g / dt < avg: return k
        return n - 1
    def stopB():
        for k in range(n):
            if t[k] - T0 > T0: return k
        return n - 1
    name = Path(f).name.replace("nc_r_", "").replace("_s1_ours.log.gz", "")
    a, b = stopA(), stopB()
    print(f"{name:22s} r: {n:3d} 巡 {t[-1]:7.2f}s 界 {obj[-1]:.6g} | A: {a+1:3d} 巡 {t[a]:7.2f}s 界 {obj[a]:.6g} | B: {b+1:3d} 巡 {t[b]:7.2f}s 界 {obj[b]:.6g} | 前 {T0:.2f}s")
