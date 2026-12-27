# cs.sh: CROSS_SWAP 0/1/2 の比べ (1T、libt)
S=/tmp/claude-0/s/690987479085/scratchpad; cd /; export PATH=$S/venv/bin:$PATH OPENBLAS_NUM_THREADS=1 PYTHONPATH=$S/libt/python ENOMOTO_MIP_THREADS=1 ENOMOTO_DEBUG_CROSS=1; mkdir -p $S/bf/cs
for r in 0 1000 2000 3000 5000000 5001000 9030000 9031000 9055000 900000 3300000 3301000; do for l in 0 1 2; do echo "$r $l"; done; done | xargs -P 3 -L1 sh -c 'ENOMOTO_T_CROSS_SWAP=$1 timeout 1500 python3 '$S'/bf/cross.py $0 $(($0+1000)) 2>&1 | grep -aE "^CROSS|^SEED|^RES" > '$S'/bf/cs/$0_$1.txt'
echo end
