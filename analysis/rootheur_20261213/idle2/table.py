import re,sys,collections
S=sys.argv[1]
rows={};per=collections.defaultdict(dict)
for c in ["def","smr","rhasmr"]:
  for s in [1,2]:
    t=open(f"{S}/idle2/summ_{c}_s{s}.txt").read()
    tot=0;prob=None;idl=0
    for l in t.splitlines():
      m=re.match(r"== (\S+) \(壁時計 ([\d.]+) 秒\)",l)
      if m: prob=m[1];w=float(m[2]);tot+=w;per[prob][(c,s)]=w;continue
      if l.startswith("== 合計"): prob=None
      m=re.search(r"遊んだコア秒\s+([\d.]+)",l)
      if prob is None and m: idl+=float(m[1])
      if prob is None and "根の発見法など" in l:
        rw=float(re.search(r"壁\s+([\d.]+)",l)[1]);rp=float(re.search(r"遊び\s*([\d.]+)%",l)[1]);ri=float(m[1])
    rows[(c,s)]=(rw,rp,ri,idl,tot)
print("形 種 | 根の発見法段: 壁 遊び% 遊んだコア秒 | 全段の遊んだコア秒 | 14 問の壁時計合計")
for k,v in rows.items(): print(k, "%.1f %.1f%% %.1f | %.1f | %.1f"%v)
print("\n問題ごとの壁時計 (s1/s2)")
for p,d in per.items(): print(p.ljust(22)," ".join("%s %5.1f/%5.1f"%(c,d.get((c,1),0),d.get((c,2),0)) for c in ["def","smr","rhasmr"]))
