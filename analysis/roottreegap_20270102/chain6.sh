# 擬似費用の腕 (HEAD5 の依頼): chain5 の後にビルドして測る。腕は 1 回の列で全部取り直す (同じ台で続けて)
S=/tmp/claude-0/s/447483074584/scratchpad; cd /home/user/enomoto_solver/analysis/roottreegap_20270102; source $S/savefn.sh
while pgrep -f "scratchpad/chain[45].sh" >/dev/null; do sleep 5; done
(cd /home/user/es_rtgd; CARGO_TARGET_DIR=$PWD/target cargo build --release > $S/bld.out 2>&1 || { tail -30 $S/bld.out; exit 1; }; cp target/release/lib_core.so python/enomoto_solver/_core.so; git diff > /home/user/enomoto_solver/analysis/roottreegap_20270102/diag.patch) || exit 1
echo ビルド済み
F=500+4500+35000
RTG_P=uct-subprob,neos-3024952-loue,blp-ic98,roll3000 python3 runq.py pcarm.jsonl /home/user/es_rtgd/python 1 1,2 300 "def=ENOMOTO_RTG_X=0;force=ENOMOTO_RTG_FORCE=$F;nopc=ENOMOTO_RTG_FORCE=$F,ENOMOTO_RTG_NOPC=1;pctree=ENOMOTO_RTG_PCTREE=$F"
save "擬似費用を渡さないやり直しと、擬似費用だけで木を作り直す腕"
