"""(秒+10) の比 (B / 0.3.4) の幾何平均と 95% 区間 (問題の取り直し 20000 回)。時間切れは上限の秒とみなす。r35.py 出力…"""
import sys,json,math,random
for f in sys.argv[1:]:
    d={}
    for l in open(f):
        r=json.loads(l); d.setdefault(r[0],{})[r[1]]=r[2:]
    for nm,sel in (("全部",lambda v:True),("両方解けた",lambda v:all(x[0]=="optimal" for x in v.values()))):
        L=[math.log((v["libm5" if 0 else "libk5"][1]+10)/(v["libm4"][1]+10)) for v in d.values() if len(v)==2 and None not in (v["libm4"][1],v["libk5"][1]) and sel(v)]
        random.seed(1); n=len(L); q=sorted(sum(random.choices(L,k=n))/n for _ in range(20000))
        print(f.split("/")[-1],nm,n,"比 %.4f [%.4f, %.4f]"%(math.exp(sum(L)/n),math.exp(q[500]),math.exp(q[19499])))
