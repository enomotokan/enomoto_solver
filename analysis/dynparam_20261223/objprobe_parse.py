import json, re, sys
for l in open(sys.argv[1]):
    r = json.loads(l); out = []
    for s in r["lines"]:
        if "sub-MIP" in s or "redo" in s: continue
        m = re.search(r"root objective probing: skipped \(gap ([\d.e+-]+).*?, (\d+) fractional", s)
        if m: out.append(f"R-skip g={float(m[1]):.3f} c={m[2]}"); continue
        m = re.search(r"root objective probing: gap ([\d.e+-]+), (\d+) fractional binaries, (\d+) probed \((\d+) passes\), (\d+) fixed.*?(both sides infeasible)?.*\(([\d.]+)s\)", s)
        if m: out.append(f"R g={float(m[1]):.3f} c={m[2]} pr={m[3]} fx={m[5]}{' PROVED' if 'both sides' in s else ''} {m[7]}s"); continue
        m = re.search(r"OBJPROBE p: round (\d+): gap ([\d.e+-]+), (\d+) probed, (\d+) fixed, (\d+) fixed by reduced", s)
        if m: out.append(f"p{m[1]} g={float(m[2]):.3f} pr={m[3]} fx={m[4]}+{m[5]}{' PROVED' if 'no solution better' in s else ''}")
    print(f"{r['problem']:22s} {r['status'][:4] if r['status'] else '-'} {r['time'] or 0:6.1f} | " + "; ".join(out))
