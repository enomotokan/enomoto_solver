# RENS だけ (only) と RENS 以外だけ (off) に札 poor を分ける。版 rx、4T、600 秒
S=/tmp/claude-0/s/987882697773/scratchpad; B=/home/user/mps_bench
L=ENOMOTO_MIP_FJSYNC_LABEL=1
r() { [ -s $S/one/rx_$1_s$2_$3.out ] && { echo "済 $1 $2 $3"; return; }; case $3 in base) e=;; only) e="$L ENOMOTO_X_RENS=only";; off) e="$L ENOMOTO_T_MIP_FJ_POOR_GAP=0 ENOMOTO_X_RENS=off";; esac; bash $S/one.sh rx rx_$1_s$2_$3 $B/$1.mps 4 600 ENOMOTO_T_MIP_SEED=$2 $e; }
for s in 1 2 3; do for a in base only off; do r tbfp-network $s $a; done; done
for s in 1 2; do for a in only off base; do r s250r10 $s $a; done; done; echo RXDONE
