# ct.sh: 52 節の札 3 つ (CROSS_SWAP・REFINE_CERT・LEROW_ROUND) の 切/入/CERT=2 (1T、libt)
S=/tmp/claude-0/s/690987479085/scratchpad; cd /; export PATH=$S/venv/bin:$PATH OPENBLAS_NUM_THREADS=1 PYTHONPATH=$S/libt/python ENOMOTO_MIP_THREADS=1 ENOMOTO_DEBUG_REFINECERT=1; mkdir -p $S/bf/ct5
r(){ case $2 in 0) e="ENOMOTO_T_CROSS_SWAP=0 ENOMOTO_T_REFINE_CERT=0 ENOMOTO_T_LEROW_ROUND=0";; 1) e="Z=1";; 2) e="ENOMOTO_T_REFINE_CERT=2";; esac
env $e timeout 2400 python3 $S/bf/cross.py $1 $(($1+1000)) 2>&1 | grep -aE "^REFINECERT|^SEED|^RES" > $S/bf/ct5/$1_$2.txt; }; export -f r; export S
for x in 0 1000 2000 3000 5000000 5001000 9030000 9031000 9055000 900000 3300000 3301000; do for l in 0 1 2; do echo "$x $l"; done; done | xargs -P 4 -L1 bash -c 'r $0 $1'
echo end
