"""iterobj.sh の出力の集計 (試しの秒の割合ごとの、双対の目的の伸びの和と実行不能の行数): python3 iterobj.py <出力の置き場>"""
import glob, json, re, sys
for f in sorted(glob.glob(sys.argv[1] + "/*.jsonl")):
    for l in open(f):
        r = json.loads(l); on = 0; t = []; g = 0.0; end = ""
        for x in r["L"]:
            if "interior-point work" in x: on = 1; t = []; g = 0.0
            if "two-phase" in x: end = x; on = 0
            m = on and re.search(r"^([\d.]+) ITERLOG it=(\d+) .*theta=(\S+) dj=(\S+) .*inf=(\d+)", x)
            if m:
                if int(m[2]) == 0 and t: print("  やり直し", m[1])
                g += float(m[3]) * float(m[4]); t.append((float(m[1]), int(m[2]), g, int(m[5])))
        if not t: print(r["p"], "なし", end[:100]); continue
        a, b = t[0][0], t[-1][0]; print("==", r["p"], re.search(r": (\w+) \(used", end)[1], f"{b - a:.1f} 秒 {len(t)} 反復")
        k = 0
        for i in range(0, 11):
            while k + 1 < len(t) and t[k][0] < a + (b - a) * i / 10: k += 1
            print(f"  {i*10}% it={t[k][1]} 伸び={t[k][2]:.5g} 破れ={t[k][3]}")
