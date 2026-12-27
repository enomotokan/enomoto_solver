#!/bin/bash
# 札 ROWDOM_PRE=c と SPARSIFY_SIGN=m を両方つけた fuzz (作業木の根から: bash fuzz9.sh <ログの置き場>)。働いた回数もログ (ENOMOTO_MIP_LOG) から数える。
set -u
L=$1; mkdir -p $L
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_ROWDOM_PRE=c ENOMOTO_MIP_SPARSIFY_SIGN=m PYTHONPATH=$PWD/python
one() { n=$1 t=$2; shift 2; ENOMOTO_MIP_THREADS=$t timeout 1500 python3 "$@" > $L/${n}_t$t.log 2>&1; echo "$n ${t}T rc=$? | $(grep -vE '^MIP|^HNF|^LCG' $L/${n}_t$t.log | tail -1 | cut -c1-160)"; }
export -f one; export L
for t in 1 4; do
  for f in clique binpack unitcoef pairrow vs_highs fixed_charge implint symmetric; do echo "$f $t scripts/mip_fuzz_$f.py 300 0"; done
done | xargs -P 3 -L 1 bash -c 'one "$@"' _
