export LD_LIBRARY_PATH=/usr/local/lib OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_T_MIP_JITTER="$2,$3" ENOMOTO_T_MIP_CAREFUL_RST=$1
cd /tmp/claude-0/s/690987479085/scratchpad/wtn; o=/tmp/claude-0/s/690987479085/scratchpad/bf/jit/$1_$3_$2; /tmp/claude-0/s/690987479085/scratchpad/bf/tb_rst points_using_the_tolerance --nocapture > $o 2>&1
echo "$1 $3 $2 $(grep -ac 'FAILED' $o) $(grep -ac 'solving without presolve' $o) $(grep -ac 'CAREFUL_1T' $o) $(grep -ac 'BESTGUARD: returning' $o)"
