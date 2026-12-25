"""過去の記録の LCGTHREAD の行から、「閉じた」を捨てられて空回りした疑いの回 (closed_at が null で、区切りが衝突の 20 倍を超え 5000 以上) を数える。
python scan_drop.py > scan_drop.txt。問題の名前は行の中 (jsonl の name など) か、ファイルの名前から取る"""
import re, os, sys, glob, json, collections
names = {l.strip() for l in open(sys.argv[1])} if len(sys.argv) > 1 else set()
pat = re.compile(r'LCGTHREAD: (\{.*?\})')
tot = collections.Counter(); sus = collections.defaultdict(list); recs = 0; seen = set()
for r, _, fs in os.walk("analysis"):
    for f in fs:
        p = os.path.join(r, f)
        if f.endswith((".py", ".md", ".sh")) or os.path.getsize(p) > 3e8: continue
        try: fh = open(p, errors="replace")
        except OSError: continue
        for ln in fh:
            for m in re.finditer(r'\\?"lcg_secs\\?": ?([0-9.]+), \\?"conflicts\\?": ?(\d+), \\?"restarts\\?": ?(\d+), \\?"rounds\\?": ?(\d+)(.{0,200})', ln):
                recs += 1
                c, rd = int(m[2]), int(m[4]); q = re.search(r'closed_at\\?": ?(null|[0-9.]+)', m[5])
                nm = re.search(r'"(?:name|prob|problem|inst|instance)": ?"([^"]+)"', ln); nm = nm[1] if nm else f
                k = (r, nm, m[0][:90])
                if k in seen: continue
                seen.add(k); tot[nm] += 1
                if q and q[1] == "null" and rd >= 5000 and rd > 20 * max(c, 1): sus[nm].append((r.split("/")[1], float(m[1]), c, rd))
print("記録", recs, "重なりを除いて", len(seen), "疑い", sum(map(len, sus.values())), "問題", len(sus))
for n, v in sorted(sus.items(), key=lambda t: -len(t[1])): print(n, f"{len(v)}/{tot[n]}", v[-1])
