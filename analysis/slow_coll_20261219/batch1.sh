#!/bin/bash
D=$(dirname "$(readlink -f "$0")")
bash $D/series.sh tip
bash $D/series.sh v021
bash $D/series.sh tip ENOMOTO_MIP_ROWSYMH=0
