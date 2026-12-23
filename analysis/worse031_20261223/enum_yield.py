"""enum_run.py --trace のログから、1 回目の P の (a) 行の列挙の得 ÷ 手間 (上限までと、延長の中の窓ごと) と (b) 列の探りの得 ÷ 手間を並べる。
    python3 -I enum_yield.py 既定のログの置き場 PRBEXT=0 のログの置き場 問題...
得 = 列挙は enumdbg の gain (締め + 同値)、列の探りは capdbg の units (固定) + equiv (同値) の増え。手間は pwork (1e9 あたり)。"""
import re, sys


def enum1(t):
    pts = []
    for r, n, w, c, g in re.findall(r"enumdbg rows (\d+) of (\d+) pw (\S+) cap (\S+) lg \S+ gain (\d+)", t):
        if pts and int(r) < pts[-1][0]: break
        pts.append((int(r), float(w), int(g))); N, C = int(n), float(c)
    return pts, N, C


def sweep1(t):
    p = []
    for pr, w, u, e in re.findall(r"capdbg probed (\d+) pwork (\S+) .*?units (\d+) cont \d+ equiv (\d+)", t):
        if p and int(pr) < p[-1][0]: break
        p.append((int(pr), float(w), int(u), int(e)))
    return p


def y(g, w): return f"{g / max(w, 1) * 1e9:.0f}"


def first(f):
    # 1 回目の P の終わり (PRELCG P: の行) まで
    t = open(f).read(); k = t.find("PRELCG P: probing by the LCG engine"); j = t.find("\n", k)
    return t[:j] if k >= 0 else t


for p in sys.argv[3:]:
    a, b = first(f"{sys.argv[1]}/{p}.txt"), first(f"{sys.argv[2]}/{p}.txt")
    pts, N, C = enum1(a)
    k = next((i for i, q in enumerate(pts) if q[1] > C), len(pts) - 1)
    base = (pts[k][2] - pts[0][2], pts[k][1] - pts[0][1])
    win, last = [], pts[k]
    for q in pts[k + 1:]:
        if q[1] - last[1] >= C: win.append(y(q[2] - last[2], q[1] - last[1])); last = q
    ex = (pts[-1][2] - pts[k][2], pts[-1][1] - pts[k][1])
    print(f"{p}: 列挙 {pts[-1][0]}/{N} 行、上限まで 得 {base[0]} ({y(*base)}/1e9)、延長 得 {ex[0]} 手間 {ex[1]:.2e} ({y(*ex)}/1e9)、窓ごと {' '.join(win[:14])}")
    for nm, t in (("既定", a), ("PRBEXT=0", b)):
        s = sweep1(t); q = re.search(r"PRELCG P: probing by the LCG engine: (\d+) of (\d+) binaries.*?, (\d+) fixed, (\d+) bounds tightened, \d+ pairs, (\d+) equivalences", t)
        e = re.search(r"enumeration ([\d.]+)s", t)
        sw = f"列の探り {s[0][0]}→{s[-1][0]} 列 固定 +{s[-1][2] - s[0][2]} 同値 +{s[-1][3] - s[0][3]} 手間 {s[-1][1] - s[0][1]:.2e} ({y(s[-1][2] - s[0][2] + s[-1][3] - s[0][3], s[-1][1] - s[0][1])}/1e9)" if len(s) > 1 else "列の探り なし"
        print(f"   {nm}: {sw}; P の結果 {q.groups() if q else None} 列挙 {e[1] if e else '?'} 秒")
