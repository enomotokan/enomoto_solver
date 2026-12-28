"""HiGHS の解 sol/*.sol を、0 でない列だけの「名前 値」にして sol/*.nz.gz に残す (.sol は大きいので git に入れない)。"""
import glob, gzip, io, os
for f in sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "sol/*.sol"))):
    n = k = 0
    with open(f) as g, io.TextIOWrapper(gzip.GzipFile(f[:-4] + ".nz.gz", "wb", mtime=0)) as o:   # 時刻を入れず、中身が同じなら同じファイルにする
        h = None
        for l in g:
            if l.startswith("Rows"): break
            if h is None:
                if "Primal" in l: h = l.index("Primal") + 6   # 値の欄の右端
                continue
            if not l.strip(): continue
            n += 1; v = l[:h].split()[-1]; name = l.split()[-1]
            if abs(float(v)) > 1e-12: k += 1; o.write(f"{name} {v}\n")
    print(os.path.basename(f), n, k, os.path.getsize(f[:-4] + ".nz.gz"))
