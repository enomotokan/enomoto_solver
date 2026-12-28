#!/bin/bash
# HiGHS 1.16.1 の診断版 (rootsubmip_20261227/subdiag.patch) を 1T・600 秒・種 1 で 7 問に流す (3 列)
cd /home/user/enomoto_solver
export HIGHS_SUBDIAG=1 OPENBLAS_NUM_THREADS=1
printf '%s\n' satellites2-40 academictimetablesmall nexp-150-20-8-5 neos-3216931-puriri neos-848589 s250r10 brazil3 | xargs -P 3 -I{} sh -c '/tmp/claude-0/s/989229819787/scratchpad/hdiag .miplib_cache/{}.mps 600 1 2>&1 | gzip > analysis/badinc_20261228/hlogs/{}_s1.log.gz'
echo HGO_DONE
