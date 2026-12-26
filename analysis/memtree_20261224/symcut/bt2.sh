set -e
S=/tmp/claude-0/s/646460386404/scratchpad; cd /home/user/enomoto_solver; H=$(git rev-parse HEAD)
cd /home/user/es_main034; git checkout -q -- .; git checkout -q --detach $H; true
python3 - <<'P'
f='src/mip/solver.rs'; s=open(f).read()
a="    pub(super) fn try_incumbent(&mut self, mut x: Vec<f64>) -> bool {\n"; assert s.count(a)==1
s=s.replace(a,a+"""        if !self.params.submip && super::heuristics::SUBMIP_DEPTH.with(|d| d.get()) == 0 && env_str!("ENOMOTO_MIP_DEBUG_HIDE_SOL").is_some() {
            if x.len() == self.p.n && self.p.is_feasible(&x, 1e-6) {
                let z = self.p.offset + x.iter().zip(&self.p.cost).map(|(a, b)| a * b).sum::<f64>();
                let mut g = super::symcut::HIDDEN.lock().unwrap();
                *g = g.min(z);
            }
            return false;
        }
""")
a="    fn tree_restart_due(&mut self, plunge: Option<&OpenNode>) -> bool {\n"; assert s.count(a)==1
s=s.replace(a,a+"""        if let Some(n) = env_str!("ENOMOTO_MIP_DEBUG_TREE_RST").and_then(|v| v.parse::<u64>().ok()) {
            return !self.params.submip && self.snap.is_none() && self.pool_tid == 0 && self.params.restarts < 6 && self.nodes as u64 >= n && (self.pool.is_none() || self.race_done);
        }
""")
open(f,'w').write(s)
f='src/mip/symcut.rs'; s=open(f).read()
s=s.replace("pub(crate) fn on() -> bool {","pub(crate) static HIDDEN: std::sync::Mutex<f64> = std::sync::Mutex::new(f64::INFINITY);\n\npub(crate) fn on() -> bool {",1)
a="    super::dump_mps(p, &format!"; assert s.count(a)==1
s=s.replace(a,"    let cut = if env_str!(\"ENOMOTO_MIP_DEBUG_HIDE_SOL\") == Some(\"raw\") { cut } else { cut.min(*HIDDEN.lock().unwrap()) };\n"+a)
open(f,'w').write(s)
P
export CARGO_PROFILE_RELEASE_DEBUG=line-tables-only RUSTFLAGS="-C force-frame-pointers=yes"; nice -n 19 cargo build --release -j4 2>&1 | tail -1
A=/home/user/es_ab/st2h; mkdir -p $A; rm -rf $A/python; cp -r python $A/; cp --remove-destination target/release/lib_core.so $A/python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so; git checkout -q -- .
echo BTDONE
