"""b (ROOTPAR2 w の持ち越し) が木の間に裏で使った秒を、ログ (.err か .log.gz) から数える: python3 defer_secs.py ログ..."""
import gzip, re, sys
D = re.compile(r"ROOTPAR2 w: deferring the parallel sub-MIP \((.*)\) to the tree \(([0-9.]+)s after its start, ([0-9.]+)s\)")
F = re.compile(r"SUBCAP B: deferred sub-MIP \((.*)\) done at node (\d+) \(([0-9.]+)s after its start\), incumbent (.*) -> (.*)$")
E = re.compile(r"solve returned \w+ after ([0-9.]+)s")
for fn in sys.argv[1:]:
    op = gzip.open if fn.endswith(".gz") else open
    lines = op(fn, "rt", errors="replace").read().splitlines()
    pend, secs, n, nd, imp, end = [], 0.0, 0, 0, 0, None
    for l in lines:
        if m := D.search(l): pend.append([m[1], float(m[2]), float(m[3])]); n += 1
        elif m := F.search(l):
            k = next((i for i, p in enumerate(pend) if p[0] == m[1]), None)
            if k is not None:
                p = pend.pop(k); secs += float(m[3]) - p[1]; nd += 1; imp += m[4] != m[5]
        elif m := E.search(l): end = float(m[1])
    for p in pend:
        if end is not None: secs += max(end - p[2], 0.0)
    print(f"{fn.split('/')[-1]}\tdefer {n}\tdone {nd}\timproved {imp}\tthread-secs {secs:.1f}\tend {end}")
