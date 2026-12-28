// 使い方: hdiag 問題.mps 秒 種 [解の書き出し先]
#include "Highs.h"
#include <cstdio>
int main(int c, char** v) {
  Highs h; h.setOptionValue("threads", 1); h.setOptionValue("time_limit", atof(v[2])); h.setOptionValue("random_seed", atoi(v[3]));
  if (h.readModel(v[1]) == HighsStatus::kError) return 1;
  h.run();
  auto i = h.getInfo(); printf("HDIAG status %d obj %.12g bound %.12g nodes %lld time %.2f\n", (int)h.getModelStatus(), i.objective_function_value, i.mip_dual_bound, (long long)i.mip_node_count, h.getRunTime());
  if (c > 4) h.writeSolution(v[4], 0);
}
