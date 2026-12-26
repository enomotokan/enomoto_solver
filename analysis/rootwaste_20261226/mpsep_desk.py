"""mpsep (既定 oqmgs の s: 前のラウンドで目的値が相対 1e-4 以下しか上がらなかったラウンドだけ回る) が回ったとみられるラウンドで、
目的値が上がったかを数える (机上。mpsep が回ったラウンドの印はログにないので、止まりの後のラウンドを mpsep のラウンドとみる)。
python3 mpsep_desk.py ログ.gz ...  → 問題ごとに: mpsep の行 (回ったラウンド数・秒)、止まりの後のラウンドの数、そのうち上がった数、最初に上がった位置"""
import gzip, re, sys
for f in sys.argv[1:]:
    t = gzip.open(f, "rt").read()
    mp = re.findall(r"MIP: mpsep: (\d+) rounds with extra points.*?([0-9.]+)s\s*$", t, re.M)
    if not mp or int(mp[0][0]) == 0: continue
    objs = [float(m) for m in re.findall(r"MIP: cut round \d+: \d+ cuts .*? obj (\S+) \(", t)]
    seg = objs  # 外側の最初の根のループだけでなく全部の行が混じる (粗い数え)
    after, rise, first = 0, 0, None
    for k in range(2, len(seg)):
        o0, o1, o2 = seg[k - 2], seg[k - 1], seg[k]
        if o1 - o0 <= 1e-4 * max(abs(o1), 1.0):
            after += 1
            if o2 - o1 > 1e-4 * max(abs(o2), 1.0):
                rise += 1
                first = first or after
    print(f"{f.split('/')[-1][:50]:50} mpsep {mp[0][0]} ラウンド {mp[0][1]} 秒 | 止まりの後 {after} ラウンド、上がった {rise} (初めて上がったのは {first} 回目)")
