<!-- air05 {'enomoto-0': 9278, 'lcg': 3338, 'e-tree': 2807, 'e-rlpp': 1115, 'enomoto-parsb-0': 550, 'e-optface': 176, 'enomoto-mip-sim': 42, 'enomoto-mip-sca': 30} -->
<!-- bnatt500 {'enomoto-1': 8853, 'e-tree': 6956, 'lcg': 5154, 'enomoto-parsb-0': 1714, 'e-optface': 175, 'enomoto-mip-sim': 74, 'enomoto-mip-sca': 61, 'enomoto-mip-ipm': 60} -->
<!-- bppc4-08 {'e-tree': 33658, 'enomoto-0': 12350, 'lcg': 455, 'enomoto-parsb-0': 318, 'e-rlpp': 154, 'python3': 24, 'e-optface': 22, 'enomoto-mip-sim': 5} -->
<!-- cvs16r128-89 {'e-tree': 21484, 'enomoto-0': 12278, 'enomoto-parsb-0': 3971, 'lcg': 2881, 'e-rlpp': 2590, 'e-optface': 1129, 'enomoto-mip-sim': 187, 'enomoto-mip-ipm': 175} -->
<!-- lectsched-5-obj {'e-tree': 19618, 'enomoto-0': 14267, 'lcg': 5201, 'enomoto-parsb-0': 1954, 'e-rlpp': 1543, 'e-optface': 318, 'enomoto-mip-sca': 65, 'enomoto-mip-ipm': 58} -->
<!-- mzzv11 {'enomoto-2': 12587, 'e-tree': 6224, 'enomoto-parsb-0': 4522, 'lcg': 3657, 'e-rlpp': 1232, 'e-optface': 922, 'enomoto-mip-ipm': 466, 'enomoto-mip-sim': 395} -->
<!-- neos-3046615-murg {'e-tree': 5758, 'enomoto-0': 2236, 'lcg': 199, 'enomoto-parsb-0': 24, 'python3': 21, 'e-rlpp': 9, 'e-optface': 2, 'enomoto-mip-sim': 1} -->
<!-- ns1116954 {'enomoto-0': 2862, 'python3': 89, 'enomoto-2': 2, 'memcap': 1, 'enomoto-1': 1, 'enomoto-3': 1, 'enomoto-drop': 1} -->
<!-- nursesched-sprint02 {'enomoto-0': 9310, 'e-rlpp': 1173, 'lcg': 1081, 'e-optface': 383, 'enomoto-mip-ipm': 82, 'enomoto-3': 80, 'enomoto-2': 74, 'enomoto-1': 68} -->
<!-- supportcase26 {'e-tree': 15762, 'enomoto-0': 13868, 'lcg': 10048, 'e-rlpp': 1420, 'e-optface': 566, 'enomoto-parsb-0': 418, 'python3': 21, 'enomoto-mip-sca': 1} -->
| 関数 | 平均 % | air05 | bnatt500 | bppc4-08 | cvs16r128-89 | lectsched-5-obj | mzzv11 | nursesched-sprint02 | supportcase26 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `tB23s::domain::Domain::analyze_multi_bumps{closure}` | 17.3 | 28.9 | 17.3 | 0.2 | 3.6 | 4.4 | 41.9 | 41.7 | 0.1 |
| `NtNtCs::tB23s::lcg::Engine` | 16.2 | 44.0 | 1.0 | 0.2 | 8.7 | 7.3 | 7.1 | 17.9 | 43.1 |
| `tB23s::domain::Domain::propagate_impl` | 15.6 | 0.7 | 21.3 | 63.7 | 2.1 | 21.8 | 9.4 | 2.3 | 3.3 |
| `N::tB23s::conflict_pool::LitConflictPool` | 10.1 | 0.5 | 15.0 | 0.0 | 51.3 | 9.4 | 2.5 | 0.5 | 1.4 |
| `tB23s::domain::Domain::update_activity_mark` | 7.2 | 0.8 | 15.6 | 2.9 | 2.2 | 27.5 | 5.0 | 2.2 | 1.6 |
| `tB23s::simplex::lu::FtLu` | 3.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 23.7 |
| `__memmove_evex_unaligned_erms` | 2.2 | 4.7 | 0.9 | 0.2 | 1.2 | 2.0 | 3.0 | 4.9 | 0.7 |
| `tB23s::domain::Domain::analyze_multi_bumps` | 2.0 | 1.0 | 3.3 | 0.0 | 6.2 | 1.6 | 2.2 | 1.8 | 0.2 |
| `tB23s::domain::Domain::lit_pos_levels` | 1.8 | 1.0 | 1.5 | 0.2 | 3.0 | 1.7 | 3.3 | 3.1 | 0.3 |
| `finish_task_switch.isra.0` | 1.7 | 0.2 | 0.2 | 11.0 | 1.0 | 0.6 | 0.7 | 0.0 | 0.2 |
| `NtN::tB23s::linlearn::LinPool` | 1.4 | 2.3 | 0.1 | 0.0 | 1.1 | 0.7 | 2.9 | 4.0 | 0.3 |
| `d9CVNm::slice::sort::shared` | 1.1 | 1.4 | 1.4 | 0.0 | 2.1 | 0.7 | 1.1 | 1.0 | 1.4 |
| `d9CVNm::iter::adapters::copied` | 1.1 | 1.8 | 0.1 | 0.0 | 0.2 | 0.3 | 3.0 | 3.1 | 0.0 |
| `tB23s::domain::Domain::set_bound` | 1.0 | 0.0 | 0.9 | 0.0 | 0.1 | 3.6 | 2.1 | 0.4 | 0.6 |
| `d9CVNm::slice::sort::unstable` | 1.0 | 1.5 | 0.4 | 0.0 | 3.4 | 0.2 | 0.6 | 0.4 | 1.2 |
| `tB23s::logic::LogicView::propagate` | 0.9 | 0.1 | 2.2 | 0.0 | 0.6 | 0.5 | 1.0 | 2.1 | 0.9 |
| `NtNtC::tB23s::linlearn::Work` | 0.9 | 2.8 | 0.0 | 0.0 | 0.6 | 0.4 | 0.9 | 2.5 | 0.0 |
| `_mi_page_malloc_zero` | 0.9 | 0.7 | 1.3 | 0.2 | 0.6 | 1.2 | 0.7 | 1.1 | 1.2 |
| `k4W9msRzi_5alloc3vec21spec_from_iter_nes::Vec::SpecFromIterNested::d9C` | 0.6 | 0.4 | 0.8 | 0.0 | 0.8 | 0.8 | 1.0 | 0.9 | 0.2 |
| `k4W9msRzi_5alloc11collections5btree3mapI::BTreeMap::set_val::SetValZST` | 0.5 | 0.1 | 1.9 | 0.0 | 0.1 | 0.7 | 0.8 | 0.3 | 0.2 |
| `tB23s::simplex::lu::FtLu{closure}` | 0.4 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 3.2 |
| `__tls_get_addr` | 0.4 | 0.0 | 0.6 | 0.7 | 0.1 | 0.6 | 0.4 | 0.2 | 0.4 |
| `NtN::d9CVNm::hash::sip` | 0.4 | 0.2 | 0.4 | 0.0 | 1.7 | 0.2 | 0.3 | 0.1 | 0.1 |
| `NtNtCs::tB23s::lcg::Engine{closure}` | 0.4 | 0.1 | 0.6 | 0.2 | 0.1 | 1.4 | 0.3 | 0.1 | 0.1 |
| `NtNtCs::tB23s::linlearn::Work` | 0.4 | 1.6 | 0.0 | 0.0 | 0.0 | 0.0 | 0.3 | 1.0 | 0.0 |
| `__memset_evex_unaligned_erms` | 0.4 | 0.2 | 0.2 | 0.0 | 0.2 | 1.1 | 0.4 | 0.4 | 0.4 |
| `_raw_spin_unlock_irqrestore` | 0.4 | 0.0 | 0.0 | 2.4 | 0.2 | 0.1 | 0.0 | 0.0 | 0.0 |
| `irqentry_exit_to_user_mode` | 0.4 | 0.3 | 0.2 | 0.2 | 0.1 | 1.0 | 0.0 | 0.0 | 1.0 |
| `tB23s::listmap::ListMap::push` | 0.3 | 0.3 | 1.6 | 0.0 | 0.1 | 0.6 | 0.1 | 0.2 | 0.0 |
| `d9CVNm::slice::sort::stable` | 0.3 | 0.4 | 0.2 | 0.0 | 0.6 | 0.0 | 0.5 | 0.6 | 0.0 |
| `mi_theap_umalloc` | 0.3 | 0.1 | 0.5 | 0.0 | 0.2 | 0.5 | 0.6 | 0.3 | 0.2 |
| `tB23s::lcg::VarHeap::pop` | 0.3 | 0.2 | 0.1 | 0.4 | 0.0 | 0.2 | 0.2 | 0.5 | 0.7 |
| `clock_nanosleep@GLIBC_2.2.5` | 0.3 | 0.0 | 0.0 | 2.0 | 0.1 | 0.1 | 0.1 | 0.0 | 0.0 |
| `k4W9msRzi_5alloc3vec21spec_from_iter_nes::Vec::SpecFromIterNested::INt` | 0.3 | 0.4 | 0.4 | 0.0 | 0.7 | 0.2 | 0.2 | 0.3 | 0.1 |
