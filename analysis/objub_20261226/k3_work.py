# k3 のログから、何が働いたかを数える: 札のあるログを全部 (python3 k3_work.py 札)
import sys,glob,gzip,re,os
L=os.path.dirname(os.path.abspath(__file__))+'/../removeC_20261224/logs/'
def work(f):
    s=gzip.open(f,'rt',errors='replace').read()
    return dict(目的の列=len(re.findall(r'^MIP: OBJUB: column \d+ .*is the objective',s,re.M))>0,
      かけ直し=len(re.findall(r'OBJUB: solution .*presolving again',s)),
      LM改善=sum(1 for a,b in re.findall(r'OBJUB 3: Local-MIP in the presolved problem from (\S+): (\S+)',s) if b!='no' and (a=='nothing' or abs(float(a)-float(b))>1e-6*max(1,abs(float(a))))),
      再スタート境界=len(re.findall(r'OBJUB: restart \d+: the objective is bounded',s)),
      再スタート=len(re.findall(r'^MIP: restart \d+ \(',s,re.M)))
if __name__=='__main__':
    for f in sorted(glob.glob(L+sys.argv[1]+'_*.log.gz')): w=work(f); print(os.path.basename(f)[len(sys.argv[1])+1:-7],' '.join(f'{k}={int(v)}' for k,v in w.items()),'| 働いた' if w['かけ直し'] or w['LM改善'] or w['再スタート境界'] else '| 働かない')
