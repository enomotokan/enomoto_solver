# 行の種類 (長さ・全部 0-1 か・等式か) を数える
import highspy, collections, sys
h=highspy.Highs(); h.setOptionValue('output_flag',False); h.readModel(f'.miplib_cache/{sys.argv[1]}.mps'); lp=h.getLp()
A=lp.a_matrix_; S=list(A.start_); I=list(A.index_); V=list(A.value_); n=lp.num_col_; m=lp.num_row_
lo=list(lp.col_lower_); up=list(lp.col_upper_); it=[int(t)!=0 for t in lp.integrality_]; rl=list(lp.row_lower_); ru=list(lp.row_upper_)
binv=[it[j] and lo[j]==0 and up[j]==1 for j in range(n)]
rows=[[] for _ in range(m)]
for j in range(n):
  for k in range(S[j],S[j+1]): rows[I[k]].append((j,V[k]))
print('cols',n,'int',sum(it),'bin',sum(binv),'rows',m)
c=collections.Counter(); ex=collections.defaultdict(list)
for i,r in enumerate(rows):
  nb=sum(binv[j] for j,_ in r)
  key=(min(len(r),9), 'allbin' if nb==len(r) else f'bin{min(nb,3)}', 'E' if rl[i]==ru[i] else 'I')
  c[key]+=1
  if len(ex[key])<2: ex[key].append((rl[i],[(round(v,2),'b' if binv[j] else ('i' if it[j] else 'c')) for j,v in r][:10],ru[i]))
for k,v in sorted(c.items(),key=str): print(k,v, ex.get(k,''))
