"""同じ走の中で、自由列・ノード・LP の反復・目的・手間の内訳がすべて同じ (秒だけ違う) サブ MIP の行を数える: python3 dup.py <log.gz>...
同じ問題を解き直したかの見分け (箱そのものは比べていない)。まったく同じ行が 2 度出た分は 1 度に数える。手間 0.3 秒未満と LP の反復 0 は除く"""
import gzip,re,sys,collections
for f in sys.argv[1:]:
    L=[l for l in gzip.open(f,"rt",errors="replace") if re.match(r"MIP: +sub-MIP: ",l)]
    U=list(dict.fromkeys(L)); c=collections.defaultdict(list)
    for l in U:
        m=re.search(r"(\d+) LP iterations",l); w=float((re.search(r"TICKS cpu ([\d.]+)",l) or [0,0])[1])
        if m and int(m[1])>0 and w>=.3: c[re.sub(r", [\d.]+s, (\d+ LP iterations)",r", \1",l)].append(w)
    tot=sum(float((re.search(r"TICKS cpu ([\d.]+)",l) or [0,0])[1]) for l in U)
    print(f.split("/")[-1],"行",len(L),"別の行",len(U),"手間",round(tot,1),"重なりの余分",sum(len(v)-1 for v in c.values()),"回",round(sum(sum(v[1:]) for v in c.values()),1),"秒")
