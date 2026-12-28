// 使い方: hd2 問題.mps [オプション=値 ...]  (1 スレッド。HIGHS_NODELP=1・HIGHS_SUBDIAG=1・HIGHS_SUBDUMP=<dir>)
#include "Highs.h"
#include <cstdio>
#include <cstring>
int main(int c, char** v) {
  Highs h; h.setOptionValue("threads", 1);
  if (h.readModel(v[1]) == HighsStatus::kError) return 1;
  for (int i = 2; i < c; ++i) { char* e = strchr(v[i], '='); if (!e) return 2; *e = 0; if (h.setOptionValue(v[i], std::string(e + 1)) != HighsStatus::kOk) { fprintf(stderr, "bad option %s\n", v[i]); return 3; } }
  h.run();
  auto i = h.getInfo(); printf("HDIAG status %d obj %.12g bound %.12g nodes %lld time %.2f iters %d\n", (int)h.getModelStatus(), i.objective_function_value, i.mip_dual_bound, (long long)i.mip_node_count, h.getRunTime(), (int)i.simplex_iteration_count);
}
