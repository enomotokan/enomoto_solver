# 手順 2: 洗い出しで価格付けが働いた問題 (dw.n>0) を、並びとスレッド数を変えて照合する。60 秒、種 1。
# 4T の ×1 を先に (HEAD5 の指定)、続いて 4T の q、1T の q。q は REORDER 既定 (q*) と ENOMOTO_MIP_REORDER=0 (q*r0) の両方
import json
PERM='/tmp/claude-0/s/756211973318/scratchpad/permdw'
A=[json.loads(l) for l in open('res_scan.jsonl')]; P=[r['problem'] for r in A if r['dw']['n']>0]
J=[[p,'ours',1,60,'x1_4T',{'THREADS':4}] for p in P]
for th in (4,1):
    for q in ('q1','q2'):
        for r0 in (False,True):
            e={'THREADS':th,**({'ENOMOTO_MIP_REORDER':'0'} if r0 else {})}
            J+=[[f'{PERM}/{p}__{q}.mps','ours',1,60,f'{q}{"r0" if r0 else ""}_{th}T',e] for p in P]
json.dump(J,open('jobs2.json','w')); print(len(P),len(J)); open('dwprobs.txt','w').write('\n'.join(P)+'\n')
