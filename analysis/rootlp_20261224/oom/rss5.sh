cd /home/user/enomoto_solver; S=/tmp/claude-0/s/696821459100/scratchpad; T=$S/wt2
eval "$(sed -n '/^run(){/p' $S/rss3.sh)"
cp $T/target/release/lib_core.so $T/python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so
ENOMOTO_MIP_LCGOBJSTEP=ol run t ol_t 300 $T
ENOMOTO_MIP_ROOTRESTART2=0 ENOMOTO_MIP_LCGMEM=1 run 0 norst_0 600 $T
ENOMOTO_MIP_ROOTRESTART2=0 ENOMOTO_MIP_LCGOBJSTEP=ol run 0 norst_ol_0 600 $T
for f in ol_t norst_0 norst_ol_0; do echo "$f $(awk 'NR%12==0{printf "%s:%.1f ",$1,$2/1048576} $2>m{m=$2} END{printf " 最大 %.1f GB",m/1048576}' $S/rss/$f.rss)"; cut -c1-220 $S/rss/$f.out; grep -cE "restart -> true|restart true" $S/rss/$f.err; done
