// prepass1 の比べ用の小さな駆動: hdrv 問題.mps [時間の上限] [presolve_only]
#include "Highs.h"
#include <cstdio>
#include <cstdlib>
#include <string>
int main(int argc, char** argv) {
  Highs h;
  h.setOptionValue("threads", 1);
  h.setOptionValue("time_limit", argc > 2 ? atof(argv[2]) : 600.0);
  h.setOptionValue("log_dev_level", 1);
  h.setOptionValue("mip_rel_gap", 1e-4);
  if (h.readModel(argv[1]) != HighsStatus::kOk) return 1;
  if (argc > 3) { h.presolve(); printf("presolve done %s\n", h.presolveStatusToString(h.getModelPresolveStatus()).c_str()); return 0; }
  h.run();
  printf("status %s obj %.10g\n", h.modelStatusToString(h.getModelStatus()).c_str(), h.getInfo().objective_function_value);
  return 0;
}
