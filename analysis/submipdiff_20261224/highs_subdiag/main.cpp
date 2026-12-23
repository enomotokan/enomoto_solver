// 計測用の小さな CLI: highs <mps> <time_limit> <seed> [objective_bound (最小化の向き、オフセット込み)] [max_nodes]
#include <cstdio>
#include <cstdlib>
#include <string>

#include "Highs.h"
int main(int argc, char** argv) {
  Highs h;
  h.setOptionValue("mip_rel_gap", 0.0);
  h.setOptionValue("threads", 1);
  h.setOptionValue("time_limit", atof(argv[2]));
  h.setOptionValue("random_seed", atoi(argv[3]));
  if (argc > 4 && std::string(argv[4]) != "-") h.setOptionValue("objective_bound", atof(argv[4]));
  if (argc > 5) h.setOptionValue("mip_max_nodes", atoi(argv[5]));
  if (h.readModel(argv[1]) == HighsStatus::kError) return 1;
  h.run();
  printf("RESULT status %s obj %.10g bound %.10g nodes %lld time %.2f\n",
         h.modelStatusToString(h.getModelStatus()).c_str(),
         h.getInfo().objective_function_value, h.getInfo().mip_dual_bound,
         (long long)h.getInfo().mip_node_count, h.getRunTime());
  return 0;
}
