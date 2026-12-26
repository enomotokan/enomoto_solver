"""t35.py の結果の比べ (幾何平均は time+1)。c35.py 出力"""
import sys,json,math
d={}
for l in open(sys.argv[1]):
    r=json.loads(l); d.setdefault(r[0],{})[r[1]]=r[2:]
p={n:v for n,v in d.items() if len(v)==2}; a,b="libm4","libk5"
ok=lambda v:v[0]=="optimal"
both=[n for n,v in p.items() if ok(v[a]) and ok(v[b])]
g=lambda k:math.exp(sum(math.log(p[n][k][1]+1) for n in both)/max(1,len(both)))
print(len(p),"問 解けた",*(sum(ok(v[k]) for v in p.values()) for k in (a,b)),"両方",len(both),"平均(1秒ずらし)",round(g(a),3),round(g(b),3),"合計",*(round(sum(p[n][k][1] for n in both),1) for k in (a,b)))
same=0
for n,v in sorted(p.items()):
    x,y=v[a],v[b]; s=x[0]==y[0] and x[2:4]==y[2:4]; same+=s
    f=[]
    if x[0]!=y[0]: f.append("状態")
    if ok(x) and ok(y) and abs(x[4]-y[4])>1e-6*max(1,abs(x[4])): f.append("値が違う")
    if x[6] or y[6] or None in (x[0],y[0]): f.append("異常終了")
    if ok(x) and ok(y) and abs(x[1]-y[1])>max(.5,.1*x[1]): f.append("秒")
    if f or (len(sys.argv)>2 and not s): print(n,f,"節・反復同じ" if s else "",x,y)
print("状態・ノード・反復が同じ",same)
