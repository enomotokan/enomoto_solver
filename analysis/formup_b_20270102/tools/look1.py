import sys; sys.path.insert(0,'.')
from lib import *
p=sys.argv[1]; m=read(f'../mps/{p}.mps.gz'); print(p,stat(m),'sense',m['sense'],'off',m['off'])
kinds(m)
import re,collections
pat=lambda s: re.sub(r'\d+','#',s)
print('cols',collections.Counter((pat(n),bool(i)) for n,i in zip(m['cn'],m['I'])).most_common(15)); print('rows',collections.Counter(map(pat,m['rn'])).most_common(15))
