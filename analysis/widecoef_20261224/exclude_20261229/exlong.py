import sys; sys.argv=['x','wide']; sys.path.insert(0,'/tmp/claude-0/s/690987479085/scratchpad/bf')
import exU
from concurrent.futures import ProcessPoolExecutor
src=open(exU.__file__).read().replace('tl=8','tl=230').split("if __name__")[0]
g={'__name__':'y','__file__':exU.__file__}; exec(compile(src,exU.__file__,'exec'),g)
D=g['D']
def f(s): return g['one'](s)
if __name__=='__main__':
    old=[9340502,9340515,9341478,9341505,9341906,9341713]+[int(a) for a in open('/tmp/claude-0/s/690987479085/scratchpad/bf/unp.txt').read().split()]
    with ProcessPoolExecutor(3) as ex:
        for s,a,b in ex.map(f,sorted(set(old))): print(s,'厳密',a,'契約の幅',b,'| 後 1T',D[s].get((1,1)),'4T',D[s].get((1,4)),flush=True)
