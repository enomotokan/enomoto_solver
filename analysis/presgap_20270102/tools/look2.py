from lib import *; import sys,pickle
p=sys.argv[1]; m=read(f'../inst/{p}.mps.gz'); print(stat(m)); kinds(m,16,8); g=hpre(m,threads=1); print('HiGHS の後',stat(g)); kinds(g,16,8); pickle.dump((m,g),open(p+'.pkl','wb'))
