import sys, numpy as np
d=np.fromfile(sys.argv[1],dtype='<u8')
p=0;k=0
while p<len(d):
    m=int(d[p]);p+=1;nnz=0;start=p-1
    for i in range(m):
        l=int(d[p]);p+=1+2*l;nnz+=l
    print(k,m,nnz,start*8,(p-start)*8);k+=1
