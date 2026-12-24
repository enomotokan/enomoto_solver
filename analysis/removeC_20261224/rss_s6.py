"""走っている求解の最大 RSS (/proc の VmHWM) を 1 秒ごとに見て、pid ごとの最後の値を残す。python3 rss_s6.py <出力.json> <見張る親の pid>"""
import json, os, re, sys, time
o = {}
while os.path.exists(f"/proc/{sys.argv[2]}"):
    for q in filter(str.isdigit, os.listdir("/proc")):
        try:
            c = open(f"/proc/{q}/cmdline").read()
            if "--worker-ours" not in c: continue
            e = open(f"/proc/{q}/environ").read(); m = re.search(r"VmHWM:\s+(\d+)", open(f"/proc/{q}/status").read())
            n = re.search(r"ENOMOTO_MIP_NOCONST=([^\0]*)", e); t = re.search(r"ENOMOTO_MIP_THREADS=(\d+)", e); s = re.search(r"ENOMOTO_T_MIP_SEED=(\d+)", e)
            if m: o[q] = [re.search(r"([^/\0]+)\.mps", c)[1], s[1], t[1], n[1] if n else "", int(m[1]) // 1024]
        except (OSError, TypeError): pass
    json.dump(sorted(o.values()), open(sys.argv[1], "w")); time.sleep(1)
