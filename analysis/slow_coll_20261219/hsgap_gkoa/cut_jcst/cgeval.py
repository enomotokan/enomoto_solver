import json,highspy,numpy as np,collections,sys
mps, cutf = sys.argv[1:3]
cuts=json.load(open(cutf))[0]
h0=highspy.Highs();h0.setOptionValue("output_flag",False);h0.readModel(mps)
lp=h0.getLp();n=lp.num_col_
def mk():
  h=highspy.Highs();h.setOptionValue("output_flag",False);h.readModel(mps)
  h.changeColsIntegrality(n,np.arange(n,dtype=np.int32),np.zeros(n,dtype=np.uint8));return h
def lpval(sel):
  h=mk()
  for k in sel:
    ix,vv,l,u=cuts[k];h.addRow(l,u,len(ix),np.array(ix,dtype=np.int32),np.array(vv))
  h.run();return h.getInfo().objective_function_value
base=lpval([]);allv=lpval(range(len(cuts)));print('LP',base,'all',allv,len(cuts))
gain=sorted(((lpval([k])-base,k) for k in range(len(cuts))),reverse=True)
print('single top',[(round(g,3),k) for g,k in gain[:10]])
# 貪欲に足して、全部の界の 95% に届く本数
sel=[];cur=base;rest=[k for _,k in gain]
while cur<base+0.95*(allv-base) and rest:
  best=None
  for k in rest[:60]:
    v=lpval(sel+[k])
    if best is None or v>best[0]: best=(v,k)
  sel.append(best[1]);rest.remove(best[1]);cur=best[0]
  print(len(sel),round(cur,4),best[1])
json.dump(sel,open(cutf+'.greedy.json','w'))
