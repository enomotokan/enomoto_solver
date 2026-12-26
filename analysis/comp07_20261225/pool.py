"""timtab1 4T・rout 1T の A / 切 を、確かめの種 (new4t・new1t) と切り分けの種 (iso4・iso1) で合わせる。腕どうし (B / A、K / A) の比も。python pool.py"""
import io, contextlib
with contextlib.redirect_stdout(io.StringIO()): from newsum import *
T.update({15: 2.145, 20: 2.093, 25: 2.064})
def lr(f, n, z, a):
    v = rd(f"{W}/{f}")[n]; return {s: math.log((v[s, a]["time"] + 1) / (v[s, z]["time"] + 1)) for s, q in v if q == a and (s, z) in v}
for n, f, g in (("timtab1", "new4t.txt", "iso4.txt"), ("rout", "new1t.txt", "iso1.txt")):
    p, q = lr(f, n, "a0", "aA"), lr(g, n, "a0", "aA"); print(n, "確かめ", len(p), sorted(p, key=int), ci(list(p.values())), "切り分け", ci(list(q.values())), "合わせて", len(p) + len(q), ci(list(p.values()) + list(q.values())))
for f, n in (("iso4.txt", "timtab1"), ("iso1.txt", "rout"), ("gain4.txt", "comp07-2idx"), ("gain4.txt", "istanbul-no-cutoff")):
    print(n, "B/A", ci(list(lr(f, n, "aA", "aB").values())), "K/A", ci(list(lr(f, n, "aA", "aK").values())))
