"""書き出した LP が、記録 (ROOTLP_SIMPLEX の n・m) と同じ LP かを確かめる: python3 dumpchk.py <置き場>…。止めるのが間に合わず、次の LP で上書きされた .mps を挙げる。"""
import glob, json, os, sys
for d in sys.argv[1:]:
    ok = bad = 0
    for g in sorted(glob.glob(d + "/*_dump.log")):
        L = [l for l in open(g, errors="replace") if l.startswith("ROOTLP_SIMPLEX")]; f = g[:-9] + ".mps"
        if not L or not os.path.exists(f): print("書き出しなし", os.path.basename(f)); continue
        h = json.loads(L[0].split(None, 1)[1]); m = 0; sec = ""; cols = set()
        for l in open(f):
            if l[0] not in " \t": sec = l.split()[0]; continue
            if sec == "ROWS": m += l.split()[0] != "N"
            elif sec == "COLUMNS" and "MARKER" not in l: cols.add(l.split()[0])
            elif sec in ("RHS", "BOUNDS"): break
        if m != h["m"] or len(cols) > h["n"]: bad += 1; print("上書き", os.path.basename(f), "記録", h["n"], h["m"], "中身", len(cols), m, "行数", len(L))
        else: ok += 1
    print(d, "正しい", ok, "上書き", bad)
