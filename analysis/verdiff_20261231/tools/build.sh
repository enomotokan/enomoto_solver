set -e
b() { git -C /home/user/enomoto_solver worktree add -q --detach /home/user/vd/$1 $2; cd /home/user/vd/$1; cargo build --release 2>&1 | tail -1; cp target/release/lib_core.so python/enomoto_solver/_core.$(python3 -c "import sysconfig; print(sysconfig.get_config_var('SOABI'))").so; git rev-parse HEAD; md5sum python/enomoto_solver/_core*.so; PYTHONPATH=$PWD/python bash scripts/preflight.sh | tail -4; mv target/release/build /tmp/ 2>/dev/null || true; rm -rf target /tmp/build; }
b old4 fc5a09caf1; b old1 2d4d39de54; b new c09ed37194d9b6ddb657fa7f4a8a017e6cd8d759
