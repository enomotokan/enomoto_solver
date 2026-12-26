"""HiGHS の通しの秒つきログ (札 tsd) から、根の再スタートごとの秒を出す。python3 highs_ts.py → highs_ts.json
再スタートの前の空行 = 縮め直しの始まり、「Model after restart」= 縮め直しの終わり。次の空行 (次の再スタート・報告) か、最初に処理済みノードが 1 を越えた行までが根。HiGHS のログはこの 2 つより細かい段を出さない。"""
import gzip, json, re
from pathlib import Path
out = {}
print("| 走 | 秒 (ノード) | 再スタート | 1 回目の根が終わる秒 | 縮め直し (各回) | その後の根 (各回) | 計 | 列の数 |\n|---|---|---|---|---|---|---|---|")
for f in sorted(Path("logs").glob("tsd_*_highs.log.gz")):
    L = []; T = {}
    for l in gzip.open(f, "rt", errors="replace"):
        if m := re.match(r"\[ *([\d.]+)\] ?(.*)$", l): L.append((float(m[1]), m[2].strip()))
        if m := re.search(r'\{"status".*\}', l): T = json.loads(m[0])
    R = []; first = None; cols = [re.search(r"Presolve reductions: .*columns (\d+)", s)[1] for _, s in L if "Presolve reductions" in s][:1]
    for i, (t, s) in enumerate(L):
        if m := re.match(r"Model after restart has \d+ rows, (\d+) cols", s):
            j = i - 1
            while j and L[j][1] != "": j -= 1
            t0 = L[j][0]; first = first or t0; cols.append(m[1]); end = None; seen = 0
            for t2, s2 in L[i + 2:]:
                n = re.match(r"(?:[A-Za-z] )? *(\d+) +\d+ +\d+ +[\d.]+%", s2)
                if s2 == "" or s2.startswith("Solving report") or "restart" in s2: end = t2; break
                if n:
                    seen = seen or int(n[1]) + 1
                    if int(n[1]) > seen: end = t2; break
            R.append((round(t - t0, 2), round((end or L[-1][0]) - t, 2)))
    k = f.name[:-13]; out[k] = dict(R=R, T=T, cols=cols, first=first)
    print(f"| {k} | {T.get('time', 0):.1f} ({T.get('nodes')}) | {len(R)} | {first or '–'} | {' '.join(str(a) for a, _ in R)} | {' '.join(str(b) for _, b in R)} | {sum(a + b for a, b in R):.1f} | {'→'.join(cols)} |")
json.dump(out, open("highs_ts.json", "w"))
