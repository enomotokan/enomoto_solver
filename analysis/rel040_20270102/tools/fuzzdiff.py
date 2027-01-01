"""fuzz の不一致を版で分ける: fuzzdiff.py。A だけ・B だけ・両方 (値が違えば印)。"""
import glob, json, os, re
F = "/home/user/rel040/fuzz"; D = {}
for v in "AB":
    for th in (1, 4):
        for f in glob.glob(f"{F}/x_t{th}_{v}/*.txt") + glob.glob(f"{F}/t{th}_{v}/*.log"):
            n = re.sub(r"_\d+$", "", os.path.basename(f).rsplit(".", 1)[0])
            for l in open(f, errors="replace"):
                if l.startswith("{"):
                    try: d = json.loads(l)
                    except ValueError: continue
                    if d.get("kind") == "summary" or "seed" not in d: 
                        if d.get("kind") != "summary": D.setdefault((n, th, l.strip()[:160]), {})[v] = ("他", None, None)
                        continue
                    k = "行を破る点" if "badpt" in d else "値"; D.setdefault((n, th, d["seed"], k), {})[v] = (d.get("status") or json.dumps(d, ensure_ascii=False)[:150], d.get("obj"), d.get("refs"))
                else:
                    m = re.match(r"(?:BAD|UNSOLVED|bad seed|seed|MISMATCH seed|bad) (\d{1,8})\s+(?!loose|unsolved|of)(.*)", l)
                    if m: D.setdefault((n, th, int(m[1]), l.split()[0]), {})[v] = (m[2][:170], None, None)
for t, q in (("A だけ", lambda d: "B" not in d), ("B だけ", lambda d: "A" not in d), ("両方 (答えが違う)", lambda d: len(d) == 2 and d["A"] != d["B"]), ("両方 (同じ)", lambda d: len(d) == 2 and d["A"] == d["B"])):
    K = sorted((k for k, d in D.items() if q(d)), key=str); print(f"\n## {t}: {len(K)}")
    if "同じ" not in t:
        for k in K: print(*k, *(f"{v}:{x}" for v, x in D[k].items()))
