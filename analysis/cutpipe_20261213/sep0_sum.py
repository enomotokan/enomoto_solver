# sep0.sh のログから、根のカットの周の段ごとの割合をまとめる: sep0_sum.py <ログの置き場> <スレッド数>
# SEPPROF の ms/round に rounds を掛けて秒にし、再始動 (restarts) をまたいで足す。
import sys, re, glob, os
d, th = sys.argv[1], sys.argv[2]
num = r"([0-9.]+)"
print("%-20s %6s %8s | %6s %6s %6s %6s %6s %6s" % ("問題", "rounds", "周 秒", "分離", "選び", "行足し", "LP", "pool", "他"))
tot = {}
for f in sorted(glob.glob(f"{d}/*_t{th}.log")):
    p = os.path.basename(f)[:-len(f"_t{th}.log")]
    s = dict(round=0, sep=0, face=0, pool=0, select=0, add=0, lp=0, remove=0)
    rounds = 0
    cur = None
    for line in open(f, errors="replace"):
        m = re.search(r"SEPPROF restarts \d+ rounds (\d+) \(ms/round\): round " + num + r" \| face prep " + num + " face LP " + num +
                      r".*pool " + num + " select " + num + " add_rows " + num + " LP " + num + " remove " + num, line)
        if m:
            n = int(m.group(1)); rounds += n; cur = n
            for k, g in zip(["round", "face", "facelp", "pool", "select", "add", "lp", "remove"], range(2, 10)):
                s[k] = s.get(k, 0) + n * float(m.group(g)) / 1000
            continue
        m = re.search(r"SEPPROF restarts \d+\s+sep@(cur|face) " + num, line)
        if m and cur:
            s["sep"] += cur * float(m.group(2)) / 1000
    if rounds == 0:
        print("%-20s (カットの周の記録なし)" % p); continue
    R = s["round"]
    fr = lambda x: 100 * x / R if R else 0
    other = R - s["sep"] - s["select"] - s["add"] - s["lp"] - s["pool"] - s["face"] - s.get("facelp", 0) - s["remove"]
    print("%-20s %6d %8.2f | %5.1f%% %5.1f%% %5.1f%% %5.1f%% %5.1f%% %5.1f%%" % (p, rounds, R, fr(s["sep"]), fr(s["select"]), fr(s["add"]), fr(s["lp"]), fr(s["pool"]), fr(other + s["remove"] + s["face"] + s.get("facelp", 0))))
    for k in ("round", "sep", "select", "add", "lp", "pool"):
        tot[k] = tot.get(k, 0) + s[k]
if not tot: sys.exit()
R = tot["round"]
print("合計 周 %.1f 秒: 分離 %.1f%% 選び %.1f%% 行足し %.1f%% LP %.1f%% pool %.1f%%" % (R, 100 * tot["sep"] / R, 100 * tot["select"] / R, 100 * tot["add"] / R, 100 * tot["lp"] / R, 100 * tot["pool"] / R))
