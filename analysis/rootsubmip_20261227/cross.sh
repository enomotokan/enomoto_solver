S=/tmp/claude-0/s/453630643649/scratchpad
for h in cm/h1:120 cm2/h1:120 do2/h1:120 ir1/h1:200; do d=${h%%/*}; r=${h#*/}; f=${r%:*}; t=${r#*:}
 bash $S/our.sh $S/hd_$d/$f.mps $t xs_${d}_$f ENOMOTO_MIP_DEBUG_AS_SUBMIP=1 ENOMOTO_MIP_SUBMIP_VERBOSE=1
 bash $S/our.sh $S/hd_$d/$f.mps $t xo_${d}_$f ENOMOTO_MIP_SUBMIP_VERBOSE=1
done
for p in cmflsp50-24-8-8/sub0:60 cmflsp50-24-8-8/sub3:60 neos-2746589-doon/sub0:60 neos-2746589-doon/sub2:120 irish-electricity/sub0:120 irish-electricity/sub2:120; do i=${p%:*}; t=${p#*:}; o=xh_$(echo $i|tr / _)
 HIGHS_SUBDIAG=1 OPENBLAS_NUM_THREADS=1 $S/hdiag $S/od/$i.mps $t 1 > $S/o/$o.log 2>&1
done
