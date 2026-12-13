# sep0.sh のログから、根のカットの周の時間をまとめる: sep0_sum.py <ログの置き場> <スレッド数>
# FACETIME の行 (sep・LP・loop の秒) を使い、再始動をまたいで足す。SEPPROF の sep@cur は中の小計が重なるので使わない。
# 選び・行足しは SEPPROF の ms/round × rounds。
import sys, re, glob, os
d, th = sys.argv[1], sys.argv[2]
n = r"([0-9.]+)"
print("%-20s %6s %8s | %8s %8s %8s | %6s %6s" % ("問題", "rounds", "周 秒", "分離 秒", "LP 秒", "選び 秒", "LP/周", "分離/周"))
T = dict(loop=0, sep=0, lp=0, sel=0)
for f in sorted(glob.glob(f"{d}/*_t{th}.log")):
    p = os.path.basename(f)[:-len(f"_t{th}.log")]
    s = dict(loop=0, sep=0, lp=0, sel=0, rounds=0)
    for line in open(f, errors="replace"):
        m = re.search(r"FACETIME root restarts \d+ rounds (\d+): sep " + n + r"s \(face " + n + r"s.*LP " + n + r"s, loop " + n + "s", line)
        if m:
            s["rounds"] += int(m.group(1)); s["sep"] += float(m.group(2)); s["lp"] += float(m.group(4)); s["loop"] += float(m.group(5))
        m = re.search(r"SEPPROF restarts \d+ rounds (\d+) \(ms/round\).*select " + n + " add_rows " + n, line)
        if m:
            s["sel"] += int(m.group(1)) * (float(m.group(2)) + float(m.group(3))) / 1000
    if s["loop"] == 0:
        print("%-20s (根のカットの周の記録なし)" % p); continue
    print("%-20s %6d %8.2f | %8.2f %8.2f %8.2f | %5.1f%% %5.1f%%" % (p, s["rounds"], s["loop"], s["sep"], s["lp"], s["sel"], 100 * s["lp"] / s["loop"], 100 * s["sep"] / s["loop"]))
    for k in T: T[k] += s[k]
if T["loop"]:
    print("合計 周 %.1f 秒: 分離 %.1f%% LP の解き直し %.1f%% 選び+行足し %.1f%%" % (T["loop"], 100 * T["sep"] / T["loop"], 100 * T["lp"] / T["loop"], 100 * T["sel"] / T["loop"]))
