import json,gzip,math,os,sys
# Jhri の 1T (res_rp_t1_s{1,2}_Jhri.jsonl) から、WS と WS+nr の組で RSTPREV が当たったかを見る (8 節)
P58=set(json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','actc2_20261210','shards.json')))['P58'])
def sg(t): return math.log(t+10)
def rp(tag,p,s):
    f=f'logs/{tag}_{p}_s{s}_ours.log.gz'
    if not os.path.exists(f): return None
    L=[l for l in gzip.open(f,'rt',errors='replace') if 'MIP: RSTPREV' in l]
    return len(L), sum(1 for l in L if '-> block' in l and 'n true' in l and 'r true' in l), L
for s in (1,2):
    R={}
    for l in open(f'res_rp_t1_s{s}_Jhri.jsonl'):
        r=json.loads(l); R[(r['tag'],r['problem'])]=r['result']
    ps=sorted({p for _,p in R})
    for p in ps:
        inp= p in P58
        ws=R.get(('rp_WS_t1',p)); wn=R.get(('rp_WSnr_t1',p)); d=R.get(('rp_def_t1',p)); n=R.get(('rp_nr_t1',p))
        hw=rp('rp_WSnr_t1',p,s) or rp('rp_WSr_t1',p,s)
        src='WSnr' if rp('rp_WSnr_t1',p,s) else ('WSr' if rp('rp_WSr_t1',p,s) else '-')
        print(s,p,'P58' if inp else 'out', 'WS',ws and (round(ws['time'],1),ws['nodes'],ws['status']), 'WSnr',wn and (round(wn['time'],1),wn['nodes'],wn['status']), 'hit(%s)'%src, hw and hw[:2])
