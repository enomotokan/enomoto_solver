from lib import *; import pickle
q=pickle.load(open('turama_f.pkl','rb')); x=np.zeros(len(q['c'])); N={n:i for i,n in enumerate(q['cn'])}
for l in open('turama.sol'):
    t=l.split()
    if len(t)>=2 and t[0] in N: x[N[t[0]]]=float(t[1])
a=q['A']@x; print('最適解が書き換えた式を破る量',max(0,(q['rl']-a).max(),(a-q['ru']).max()),'目的',q['c']@x)
