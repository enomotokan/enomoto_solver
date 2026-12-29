cd "$(dirname "$0")"; cmake -S highspy-1.16.1 -B bld -G Ninja -DCMAKE_BUILD_TYPE=Release -DFAST_BUILD=ON -DBUILD_CXX_EXE=OFF -DBUILD_TESTING=OFF -DBUILD_EXAMPLES=OFF -DBUILD_SHARED_EXTRAS_LIB=OFF > cm.log 2>&1 || tail -15 cm.log
nice ninja -C bld > nj.log 2>&1 || grep -A5 "error" nj.log | head -30
L=$(find bld -name "libhighs.so*" | head -1); I=$(dirname $(find bld -name HConfig.h | head -1)); g++ -O2 -std=c++17 -Ihighspy-1.16.1/highs -Ihighspy-1.16.1/extern -I$I drv.cpp $L -Wl,-rpath,$(realpath $(dirname $L)) -o hdrv && echo OK
