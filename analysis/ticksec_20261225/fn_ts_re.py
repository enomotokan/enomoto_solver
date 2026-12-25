import re
BUILD = re.compile(r"Markowitz|factorize|FtLu::new|RowOwners|find_best|Bucket|eliminate")
LU = re.compile(r"FtLu|LuFactors|EtaFile|Markowitz|SegCol|lu::|RowOwners|basis_kernel")
LP = re.compile(r"slope_intercept_dual|DseState|simplex::(?!lu|mip_lp|crossover)|update_after_pivot")
