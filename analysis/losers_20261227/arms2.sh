# neos-911970 の続きの腕 (arms.py): 根のカットを長く回す・再スタートの判定を固定の数だけにする・HiGHS の根のカットを足した式、種 4・5 の追加
# 使い方: bash arms2.sh <scratch> <版の置き場>
S=$1; V=$2; cd "$(dirname "$0")"
while pgrep -f "arms.py $S $V 1,2,3 h,hr" > /dev/null; do sleep 5; done
R0="ENOMOTO_MIP_ROOTRESTART2=0"; NF="ENOMOTO_MIP_CUTFLAT=a ENOMOTO_T_MIP_CUT_ROUNDS=60 ENOMOTO_T_MIP_CUT_STALL=30"
r() { ARM_ENV="$2" python3 arms.py $S $V $3 $1; }
for s in 1 2 3 4 5; do
  [ $s -gt 3 ] && r h,hr,hs,hsr_dump,o,or,os,osr "" $s
  r o_rr0,os_rr0 "$R0" $s; r o_nf,osr_nf "$NF" $s; r o_nfrr0,os_nfrr0 "$NF $R0" $s
  r hsrH,osrH "" $s; r osH_rr0 "$R0" $s
done; echo 全部済み
