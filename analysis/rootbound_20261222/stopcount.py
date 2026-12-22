"""既存のログ (CUTSTOP の行がなくても、`MIP: cut round` の行から) で、最初の根のカットのループの止まり方を数える:
python3 stopcount.py <ログ.gz> ...
各問題: 第 1 段のラウンド数 (25 なら上限で止まった見込み)、第 2 段に入ったか、終わりのラウンド数、ループの秒、
直近 5 ラウンドの伸び ÷ ループ全体の伸び (r5)、1 ラウンドあたりの伸び ÷ 尺度。CUTSTOP の行があれば理由も。"""
import gzip, re, sys, json
from pathlib import Path
RD = re.compile(r"^MIP: cut round (\d+): \d+ cuts .* obj (\S+) \(([0-9.]+)s\)")
for f in sys.argv[1:]:
    obj = []; t = []; ph2 = None; reason = None; lp0 = None
    for l in gzip.open(f, "rt", errors="replace"):
        if lp0 is None:
            m = re.match(r"^MIP: root LP (\S+) \(", l)
            if m: lp0 = float(m[1])
        m = RD.match(l)
        if m:
            r = int(m[1])
            if obj and r == 0: break  # 2 つ目のループ (再スタートの後・裏など)
            obj.append(float(m[2])); t.append(float(m[3])); continue
        if "cut loop phase 2" in l and obj: ph2 = len(obj)
        if l.startswith("CUTSTOP") and reason is None:
            reason = json.loads(l.split(" ", 1)[1])["reason"]
        if l.startswith("MIP: cut loop done") and obj: break
    if not obj or lp0 is None: continue
    n = len(obj); tot = obj[-1] - lp0
    r5 = (obj[-1] - obj[-6]) / tot if n > 5 and tot > 0 else float("nan")
    name = Path(f).name.split("_ours")[0].replace("p58c_", "").replace("_s1", "")
    print(f"{name:28s} rounds {n:3d} ph2 {ph2 if ph2 else '-':>3} loop {t[-1]-t[0]:7.2f}s end {t[-1]:7.2f}s gain {tot:.4g} r5 {r5:.3f} {reason or ''}")
