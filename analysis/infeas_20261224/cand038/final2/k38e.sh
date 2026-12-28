S=/tmp/claude-0/s/879952414304/scratchpad; export OPENBLAS_NUM_THREADS=1; O=$S/o38e; cd /
r(){ PYTHONPATH=$S/$1/python timeout 1200 env $4 python3 $S/w38/rseed.py 4 $3 $2 2>/dev/null | grep -a '^RS' | sed "s|^|$1/$4 |"; }
L="A=1 ENOMOTO_T_CUT_RHS_NOISE=0 ENOMOTO_T_MIP_INT_ROWERR=3 ENOMOTO_T_ROWERR_BOUNDROW=0 ENOMOTO_T_ROWERR_LOGIC=0 ENOMOTO_T_ROWERR_SINGLE=0 ENOMOTO_T_FORCEQ_SHIFT=0 ENOMOTO_T_OFFSET_AFFINE=0 ENOMOTO_T_UNITROW_SWAP=0 ENOMOTO_T_LCG_LEAF_OPEN=0 ENOMOTO_T_MIP_POLISH_FEAS=0 ENOMOTO_T_LINLEARN_DIV_TOL=0 ENOMOTO_T_DOUBLETON_RESIDUE=0"
for e in $L; do r v38e 9128028 30 $e; done
for i in 1 2; do for e in $L; do r v38e 9118676 100 $e; done; done
for i in $(seq 10); do for v in v37b v38e; do r $v 9118608 200 A=1; done; done
echo K_END
