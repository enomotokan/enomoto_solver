W=/home/user/es_slow C=/home/user/es_slow/.miplib_cache
echo "1324574 orb8k_only $(SEED=1 python3 tsrun2.py $W $C/neos-1324574.mps 1 600 tip1_1324574_orb8k.err ENOMOTO_T_MIP_SYM_OF_SCHREIER_ORBIT=8192)"
echo "1324574 dd0_orb8k_s2 $(SEED=2 python3 tsrun2.py $W $C/neos-1324574.mps 1 600 tip1_1324574_dd0_orb8k_s2.err ENOMOTO_MIP_DEPDROP=0 ENOMOTO_T_MIP_SYM_OF_SCHREIER_ORBIT=8192)"
echo "1324574 dd0_orb8k_t4 $(SEED=1 python3 tsrun2.py $W $C/neos-1324574.mps 4 600 tip4_1324574_dd0_orb8k.err ENOMOTO_MIP_DEPDROP=0 ENOMOTO_T_MIP_SYM_OF_SCHREIER_ORBIT=8192)"
