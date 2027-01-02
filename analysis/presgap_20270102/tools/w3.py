from lib import *; import pickle
write(pickle.load(open('neos-3555904-turama.pkl','rb'))[1],'turama_h.mps')
h=read('doon_h.mps'); print(stat(h)); print(stat(read('turama_h.mps')))
