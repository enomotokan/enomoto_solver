"""G2 の部品を 1 つずつ外した伸び (根の終わりから): python3.13 abl2.py 作業所 問題 秒 外す物 [場所 root|pre]。
外す物: full (外さない)・len6 (足す行は 6 本まで)・vub1 (可変上限は整数 1 列・流れ 1 列だけ)・nodelta (最大の係数より大きい除数を使わない)・nohull (段の点の凸包なし)・cont (流れは連続の列だけ)・noclose (まとめて足すのをやめる)"""
import sys, inspect
sys.argv, a = [sys.argv[0]], sys.argv[1:]
import try1, g2
W, p, tl, off = a[:4]; at = a[4] if len(a) > 4 else "root"; src = inspect.getsource(g2)
def rep(x, y):
    global src
    assert x in src, x; src = src.replace(x, y)
if off == "len6": rep("if step > 2 * nb + 3: break", "if step > 2 * nb + 3 or step >= 6: break")
if off == "vub1": rep("if ok and F and Q and c", "if ok and len(F) == 1 and len(Q) == 1 and c")
if off == "nodelta": rep(" | {max(abs(g).max(), b) * 1.01}", " or {float(abs(g).max())}"); rep("D = sorted({round(abs(a), 10) for a in g[fr]}", "D = sorted({round(abs(a), 10) for a in g[fr] if 1}")
if off == "cont": rep("if ok and F and Q and c", "if ok and F and not any(s.I[j] for j in F) and Q and c")
if off == "nohull": rep("if s.hull:", "if False:")
if off == "noclose": rep("for cl in (False, True):", "for cl in (False,):")
exec(compile(src, "g2x", "exec"), g2.__dict__); r = try1.run(W, p, ["g2"], at, float(tl)); print(p, off, r.get("gain"), r.get("z"), r.get("rows"), r.get("rounds"), r.get("why"), r.get("over"), r.get("err"), flush=True)
