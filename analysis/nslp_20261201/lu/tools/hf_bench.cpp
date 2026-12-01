// HiGHS HFactor の計測台: lu_dump.bin (行ごと) を読み、列形式にして HFactor::build を時間計測する。
#define private public
#define protected public
#include "util/HFactor.h"
#undef private
#undef protected
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <vector>
#include <fstream>
#include <algorithm>
#include <cmath>
using namespace std;
int main(int argc, char** argv) {
  if (argc < 2) { fprintf(stderr, "usage: hf_bench dump [threshold] [reps] [pick,...]\n"); return 1; }
  double thr = argc > 2 ? atof(argv[2]) : 0.1;
  int reps = argc > 3 ? atoi(argv[3]) : 3;
  vector<int> picks;
  if (argc > 4) { char* s = argv[4]; while (*s) { picks.push_back(strtol(s, &s, 10)); if (*s == ',') s++; } }
  ifstream f(argv[1], ios::binary);
  f.seekg(0, ios::end); size_t sz = f.tellg(); f.seekg(0);
  vector<uint64_t> w(sz / 8); f.read((char*)w.data(), sz);
  size_t p = 0; int k = 0;
  while (p < w.size()) {
    HighsInt m = (HighsInt)w[p++];
    size_t p0 = p;
    // 1 回目: 列ごとの数
    vector<HighsInt> cnt(m + 1, 0);
    size_t nnz = 0;
    for (HighsInt i = 0; i < m; i++) { size_t len = w[p++]; for (size_t t = 0; t < len; t++) { cnt[w[p + 2 * t]]++; } p += 2 * len; nnz += len; }
    bool want = picks.empty() || find(picks.begin(), picks.end(), k) != picks.end();
    if (want) {
      vector<HighsInt> start(m + 1, 0);
      for (HighsInt j = 0; j < m; j++) start[j + 1] = start[j] + cnt[j];
      vector<HighsInt> pos(start.begin(), start.end() - 1), index(nnz);
      vector<double> value(nnz);
      size_t q = p0;
      for (HighsInt i = 0; i < m; i++) { size_t len = w[q++]; for (size_t t = 0; t < len; t++) { HighsInt j = (HighsInt)w[q + 2 * t]; double v; memcpy(&v, &w[q + 2 * t + 1], 8); index[pos[j]] = i; value[pos[j]++] = v; } q += 2 * len; }
      double best = 1e30; HighsInt rd = 0, kdim = 0, knel = 0, bnel = 0, inel = 0, lnz = 0, unz = 0;
      // 1 つの HFactor を使い回す (ソルバーの中と同じく作業領域は確保済み)。1 回目は捨てずに数え、最小を取る。
      HFactor hf;
      vector<HighsInt> basic(m);
      for (HighsInt j = 0; j < m; j++) basic[j] = j;
      hf.setup(m, m, start.data(), index.data(), value.data(), basic.data(), thr, 1e-10);
      for (int r = 0; r < reps; r++) {
        for (HighsInt j = 0; j < m; j++) basic[j] = j;
        auto t0 = chrono::steady_clock::now();
        rd = hf.build();
        double dt = chrono::duration<double>(chrono::steady_clock::now() - t0).count();
        best = min(best, dt);
        kdim = hf.kernel_dim; knel = hf.kernel_num_el; bnel = hf.basis_matrix_num_el; inel = hf.invert_num_el;
        lnz = hf.l_start[m]; unz = hf.u_last_p[m - 1];
      }
      printf("HF k=%d m=%d nnz(B)=%zu thr=%g time=%.4fs rank_def=%d basis_el=%d kernel_dim=%d kernel_el=%d invert_el=%d L=%d U=%d fill=%.3f\n",
             k, (int)m, nnz, thr, best, (int)rd, (int)bnel, (int)kdim, (int)knel, (int)inel, (int)lnz, (int)unz, (double)inel / bnel);
      fflush(stdout);
    }
    k++;
  }
}
