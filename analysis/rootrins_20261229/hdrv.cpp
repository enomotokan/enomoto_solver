// 計測用: hdrv <mps> <秒> <種> <打ち切り値か -> <最大ノード> <スレッド>。NONEST=1 で RENS・RINS・根の被約費用を切る
#include <cstdio>
#include <cstdlib>
#include <string>
#include "Highs.h"
int main(int c, char** v) {
  Highs h; h.setOptionValue("mip_rel_gap", 0.0); h.setOptionValue("threads", atoi(v[6])); h.setOptionValue("time_limit", atof(v[2])); h.setOptionValue("random_seed", atoi(v[3]));
  if (std::string(v[4]) != "-") h.setOptionValue("objective_bound", atof(v[4]));
  h.setOptionValue("mip_max_nodes", atoi(v[5]));
  if (getenv("NONEST")) { h.setOptionValue("mip_heuristic_run_rens", false); h.setOptionValue("mip_heuristic_run_rins", false); h.setOptionValue("mip_heuristic_run_root_reduced_cost", false); }
  if (h.readModel(v[1]) == HighsStatus::kError) return 1;
  h.run(); const HighsInfo& i = h.getInfo();
  printf("RESULT status %s obj %.10g bound %.10g nodes %lld time %.2f\n", h.modelStatusToString(h.getModelStatus()).c_str(), i.objective_function_value, i.mip_dual_bound, (long long)i.mip_node_count, h.getRunTime());
}
