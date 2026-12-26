"""根の LP の途中で時間切れになり何も返さないサブ MIP の数え (今あるログから)。python3 subroot.py <ログの場所> ...
`sub-MIP:` の行のうち、status TimeLimit・nodes 0・objective None・bound -inf・LP の反復 > 0 を数える。1 つのログ = 1 走"""
import collections, glob, gzip, os, re, sys
P = re.compile(r"sub-MIP: (\d+) free columns of (\d+), status (\w+), nodes (\d+), objective (\S+), bound (\S+), ([\d.]+)s, (\d+) LP.*? lp (\d+)")
for d in sys.argv[1:] if __name__ == "__main__" else []:
    for f in sorted(glob.glob(d + "/*.gz")):
        n = k = 0; s = ks = 0.0; end = 0.0
        try:
            for L in gzip.open(f, "rt", errors="replace"):
                m = P.search(L)
                if m:
                    n += 1; t = float(m[7]); s += t
                    if m[3] == "TimeLimit" and m[4] == "0" and m[5] == "None" and m[6] == "-inf" and int(m[8]) > 0: k += 1; ks += t
                elif L.startswith("MIP: ") :
                    m = re.match(r"MIP: +([\d.]+)s nodes", L)
                    if m: end = float(m[1])
        except (OSError, EOFError): continue
        if n: print(f"{d.split('/')[-2]}\t{os.path.basename(f)[:-7]}\t{n}\t{s:.1f}\t{k}\t{ks:.1f}\t{end:.0f}")
