#!/bin/bash
# 種 44 (abce、乱数の種 1〜3) → abc・abce の比べ (cmprun.sh) を順に。止まったら同じコマンドで続きから
cd /home/user/enomoto_solver
bash /tmp/claude-0/-home-user-enomoto-solver/6836db72-1ab4-5dfb-978f-ce7e86a2dbda/scratchpad/sr44d.sh
V=abce bash analysis/slow_coll_20261219/treerows/cmprun.sh
V=abc bash analysis/slow_coll_20261219/treerows/cmprun.sh
echo all-cmp-done
