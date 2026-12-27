# 等式の多い小さな LP・MIP (INTPROBE の台本)。使い方: eq38.sh 版…
S=/tmp/claude-0/s/879952414304/scratchpad; P=$S/w37/mip_fuzz_eqtri.py; export OPENBLAS_NUM_THREADS=1; cd /
for v in $*; do export PYTHONPATH=$S/$v/python
 for t in 1 4; do for k in lp free mix int; do echo "$v ${t}T $k $(python3 $P 4000 0 --kind $k --threads $t 2>/dev/null | tail -1 | cut -c1-300)"; done; done
 for s in 1008601 1012393 1016861 1021433; do echo "$v free 種 $s $(python3 $P 1 $s --kind free 2>/dev/null | tail -1 | cut -c1-200)"; done
 echo "$v lp skip=each $(python3 $P 4000 0 --kind all --skip each 2>/dev/null | tail -1 | cut -c1-300)"
done; PYTHONPATH=$S/${v}/python python3 $S/w38/lp3.py 2>/dev/null | grep "[14]T "; echo EQ_END
