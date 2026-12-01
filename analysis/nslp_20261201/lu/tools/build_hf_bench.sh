#!/bin/bash
# HiGHS 1.15.1 の HFactor だけを使う計測台 (hf_bench) を作る。引数: 作業場所 (HiGHS の写しと .o を置く)。
# 使い方: hf_bench <lu_dump.bin> [pivot_threshold=0.1] [回数=3] [番号,番号,...]
set -e
W=$1; T=$(cd "$(dirname "$0")" && pwd)
mkdir -p $W && cd $W
[ -d HiGHS ] || git clone -q --depth 1 --branch v1.15.1 https://github.com/ERGO-Code/HiGHS.git
(mkdir -p HiGHS/build && cd HiGHS/build && cmake .. -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF -DBUILD_TESTING=OFF >/dev/null)  # HConfig.h だけ使う
I="-IHiGHS/highs -IHiGHS/build -IHiGHS/extern"
mkdir -p obj
for f in util/HFactor util/HFactorExtend util/HFactorRefactor util/HFactorUtils util/HFactorDebug util/HVectorBase; do
  clang++ -O3 -DNDEBUG -std=c++17 $I -c HiGHS/highs/$f.cpp -o obj/$(basename $f).o
done
clang++ -O3 -DNDEBUG -std=c++17 $I -c $T/hf_stubs.cpp -o obj/hf_stubs.o
clang++ -O3 -DNDEBUG -std=c++17 $I -c $T/hf_bench.cpp -o obj/hf_bench.o
clang++ -o hf_bench obj/*.o
echo "$W/hf_bench"
