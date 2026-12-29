"""一般の整数列まで広げた分ける形・1 本の形の LP: python gen.py 前処理後の MPS ..."""
from rc import *
for f in sys.argv[1:]:
    h = load(f); cnt, hit = scan(arrays(h), True); print(os.path.basename(f), cnt); print("  LP", lp(h, None, 60), "1 本", lp(h, [(i, c, [x]) for i, c, x, _ in hit if x], 60), "分ける", lp(h, [(i, c, s) for i, c, _, s in hit], 60))
