W=/home/user/es_slow C=/home/user/es_slow/.miplib_cache
echo "culgoa nodegen $(SEED=1 python3 tsrun2.py $W $C/neos-5051588-culgoa.mps 1 600 tip1_culgoa_nodegen.err ENOMOTO_MIP_SB_NO_DEGEN_SKIP=1)"
