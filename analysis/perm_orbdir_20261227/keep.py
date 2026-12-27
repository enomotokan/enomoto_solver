"""ORBDIR=g の前処理の後の境界 (PREDUMP) を元の問題に入れて HiGHS で解き、最適解 -9 が残っているかを見る"""
import os,subprocess,sys,highspy
S='/tmp/claude-0/s/396656180060/scratchpad/'
def one(q):
    m=f'/home/user/enomoto_solver/.miplib_cache/graph20-20-1rand{q}.mps'; f=S+f'pd{q}.txt'
    if os.path.exists(f): os.remove(f)
    e=dict(os.environ,OPENBLAS_NUM_THREADS='1',PYTHONPATH=S+'wt_t/python',ENOMOTO_T_MIP_SEED='1',ENOMOTO_MIP_ORBDIR='g',ENOMOTO_MIP_DIAG_PREDUMP=f)
    subprocess.run([sys.executable,S+'wt_t/scripts/run_miplib_benchmark.py','--worker-ours',m,'--time-limit','60','--threads','1'],env=e,capture_output=True)
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('time_limit',50.0); h.readModel(m)
    L=h.getLp(); nf=nb=0
    for l in open(f):
        t=l.split()
        if t[0]!='C': continue
        nb+=1; j=int(t[1]); lo,up=float(t[4]),float(t[5]); lo=max(lo,L.col_lower_[j]); up=min(up,L.col_upper_[j]); nf+=lo==up; h.changeColBounds(j,lo,up)
    h.run(); return q or 'x1',nb,nf,str(h.getModelStatus()),h.getInfo().objective_function_value
if __name__=='__main__': print(*one(sys.argv[1] if len(sys.argv)>1 else ''))
