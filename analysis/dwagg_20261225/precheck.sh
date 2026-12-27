# 既定化の前の確かめ (作業木 wt_on、差分 default_on.patch を当てた形)。結果は /home/user/wk/pre
W=/home/user/wk/wt_on; O=/home/user/wk/pre; R=/home/user/enomoto_solver; mkdir -p $O/scr $O/lg4 $O/lg1; export OPENBLAS_NUM_THREADS=1
cd $W; export CARGO_TARGET_DIR=/home/user/wk/tgt_on
C="target.x86_64-unknown-linux-gnu.rustflags=[\"-C\",\"link-arg=-L/usr/local/lib\",\"-C\",\"link-arg=-lpython3.13\"]"
say(){ echo "$(date -u +%T) $*"; }
cargo build --release > $O/build.log 2>&1 || { say build NG; exit 1; }
rm -rf $O/py; mkdir -p $O/py; cp -r $W/python $O/py/; rm -f $O/py/python/enomoto_solver/*.so; cp $CARGO_TARGET_DIR/release/lib_core.so $O/py/python/enomoto_solver/_core.so
P=$O/py/python; say build ok
LD_LIBRARY_PATH=/usr/local/lib cargo test --release --config "$C" > $O/test1.log 2>&1; say "test 1T rc=$? $(grep -E '^test result' $O/test1.log | head -3 | tr '\n' ' ')"
ENOMOTO_MIP_THREADS=4 LD_LIBRARY_PATH=/usr/local/lib timeout 1800 cargo test --release --config "$C" --lib mip:: > $O/test4.log 2>&1; say "test 4T rc=$? $(grep -E '^test result' $O/test4.log | head -1)"
ln -sfn $R/.miplib_cache $W/.miplib_cache
PYTHONPATH=$P python3 $W/analysis/protoscreen_20261124/check_default.py > $O/cd_on.txt 2>&1; say "check_default: $(tail -1 $O/cd_on.txt)"
PYTHONPATH=$P python3 $W/analysis/protoscreen_20261124/check_default.py ENOMOTO_MIP_DWBOUND=0 > $O/cd_off.txt 2>&1; say "check_default DWBOUND=0: $(tail -1 $O/cd_off.txt)"
for t in 1 4; do bash $W/scripts/fuzz_all.sh $t ENOMOTO_T_MIP_SEED=0 on $P $O/fz > $O/fz_t$t.txt 2>&1; say "fuzz 一式 ${t}T: 行 $(wc -l < $O/fz_t$t.txt)、rc=0 でない $(grep -vc ' rc=0 panic 0' $O/fz_t$t.txt)"; done
cd $R/analysis/dwagg_20261225
f(){ env -u ENOMOTO_MIP_DWBOUND PYTHONPATH=$P ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_THREADS=$2 $3 python3 fuzz_dw.py $4 $5 > $O/dw_$1.out 2> $O/dw_$1.err; echo "$1 rc=$? $(tail -1 $O/dw_$1.out) | $(python3 lbchk.py fuzz $O/dw_$1.err | tail -1)"; }
X=ENOMOTO_MIP_DWBOUND=1vhcenx; D=ENOMOTO_T_MIP_SEED=0
f x1a 1 $X 300 2000000 & f x1b 1 $X 300 2000300 & f x1c 1 $X 300 5000 & f d1a 1 $D 300 2000600 & wait
f d1b 1 $D 300 6000 & f x4a 4 $X 150 2001000 & wait; f x4b 4 $X 150 7000 & f d4a 4 $D 150 2001200 & wait; say "ブロックの fuzz 終わり"
M=$R/analysis/midfuzz_20261225; [ $(ls /home/user/mf_mps5/dwb_*.mps 2>/dev/null | wc -l) = 300 ] || { mkdir -p /home/user/mf_mps5; python3 $M/gen.py /home/user/mf_mps5 dwb 1 300 > $O/gen.log 2>&1; }
F=($(ls /home/user/mf_mps5/dwb_*.mps | sort -V)); say "300 問: ${#F[@]} ${F[0]}"
m(){ MF_ENV="$1" MF_LOG=1 MF_KEEPLOG=$O/lg$2 MF_TMPDIR=$O/scr PYTHONPATH=$P python3 $M/run.py $O/mid_$3.jsonl $O/true.jsonl $2 0 60 "${@:4}" >> $O/mid_$3.out 2>&1; }
cp $M/truedw_JJTM.jsonl $O/true.jsonl; V=ENOMOTO_MIP_DWBOUND
for i in 0 1 2 3; do G=(); for ((j=i;j<${#F[@]};j+=4)); do G+=(${F[j]}); done; m "$V=1vhcen" 1 1T_$i "${G[@]}" & done; wait; say "300 問 1T 終わり"
m "ENOMOTO_T_MIP_JITTER=1,20 $V=1vhcen" 4 4T_0 "${F[@]}"; say "300 問 4T 終わり"
say DONE
