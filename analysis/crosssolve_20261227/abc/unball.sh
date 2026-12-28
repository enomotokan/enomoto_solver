S=/tmp/claude-0/s/929678151728/scratchpad; U=/home/user/enomoto_solver/analysis/wallclock_20261225/unb/unb.py
cd /home/user/enomoto_solver/analysis/crosssolve_20261227/abc
ulimit -v 12000000
export PYTHONPATH=$S/pyabc OPENBLAS_NUM_THREADS=1
one() { q=$1; i=$2; [ $q = q ] && export ENOMOTO_MIP_DET1T=onilkWPFGRJQ
 o=$(timeout 900 /usr/bin/env python3 -c "
import subprocess,resource,sys
r=subprocess.run(['python3','$U','1','$i'],capture_output=True,text=True)
print(r.returncode,r.stdout.strip(),r.stderr.strip().splitlines()[-1:] ,resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss//1024,'MB')"); echo "$q $i | $o"; }
export -f one; export U
for i in $(seq 0 149); do echo "d $i"; echo "q $i"; done | xargs -P 2 -L1 bash -c 'one $0 $1' > unb_all.txt; echo done
