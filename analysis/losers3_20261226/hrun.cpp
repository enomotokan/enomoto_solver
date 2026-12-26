#include "Highs.h"
#include <cstdio>
#include <string>
// 使い方: hrun <mps> 名前=値 ...
int main(int c, char** v) {
  Highs h; h.setOptionValue("threads", 1);
  for (int i = 2; i < c; ++i) { std::string s = v[i]; auto k = s.find('='); if (h.setOptionValue(s.substr(0, k), s.substr(k + 1)) != HighsStatus::kOk) return 2; }
  if (h.readModel(v[1]) == HighsStatus::kError) return 3;
  h.run();
  printf("RESULT %s obj %.10g bound %.10g nodes %lld time %.2f\n", h.modelStatusToString(h.getModelStatus()).c_str(), h.getInfo().objective_function_value, h.getInfo().mip_dual_bound, (long long)h.getInfo().mip_node_count, h.getRunTime());
}
