// hdrv MPS 種 スレッド 秒 最大節 相対ギャップ ログ
#include "Highs.h"
#include <cstdio>
#include <cstdlib>
int main(int c, char** v) {
  Highs h; h.setOptionValue("log_to_console", false); if (c > 7) h.setOptionValue("log_file", std::string(v[7]));
  if (getenv("NORRC")) h.setOptionValue("mip_heuristic_run_root_reduced_cost", false); if (getenv("NORENS")) h.setOptionValue("mip_heuristic_run_rens", false); h.setOptionValue("random_seed", atoi(v[2])); h.setOptionValue("threads", atoi(v[3])); h.setOptionValue("time_limit", atof(v[4])); h.setOptionValue("mip_max_nodes", atoi(v[5])); h.setOptionValue("mip_rel_gap", atof(v[6]));
  if (h.readModel(v[1]) == HighsStatus::kError) return 1;
  h.run(); const HighsInfo& i = h.getInfo(); const char* s = getenv("HSKIP");
  printf("END skip=%s seed=%s bound %.6f obj %.6f nodes %ld time %.1f %s\n", s ? s : "-", v[2], i.mip_dual_bound, i.objective_function_value, long(i.mip_node_count), h.getRunTime(), h.modelStatusToString(h.getModelStatus()).c_str());
}
