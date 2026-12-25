# 4 本並べて 1T の ticks・ノード・反復を比べる: tk4.py 版 問題 回数
import json,subprocess,sys,collections
S='/tmp/claude-0/s/646460386404/scratchpad/'
v,p,k=sys.argv[1],sys.argv[2],int(sys.argv[3]); c=collections.Counter()
for r in range(k):
    fs=[S+f'tk4_{i}.jsonl' for i in range(4)]
    subprocess.run(['rm','-f']+fs)
    ps=[subprocess.Popen(['python3','analysis/memtree_20261224/pair.py',f,v,'250','A',p],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,cwd='/home/user/enomoto_solver') for f in fs]
    [q.wait() for q in ps]
    for f in fs:
        for l in open(f): d=json.loads(l); c[(d['nodes'],d['lp_iters'],str(d['ticks']))]+=1
print(v,p,dict(c))
