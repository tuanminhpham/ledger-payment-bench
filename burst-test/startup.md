# Startup delays

In the [original jobs](https://github.com/tuanminhpham/ledger-payment-bench/actions/runs/52686966450), some machines stalled while installing dependencies or building their guests. A schedule that has still not started the first payment experiment after ten minutes of setup can request a standby runner. That decision is made before seeing any of its outcomes. No successful measurement is replaced. Use the original if it uploads valid measurements by its normal timeout. Otherwise use the complete standby job and record the exception. Never combine attempts or increase sample size. The only workflow change selects affected seeds on push. A manual run still launches the original 36 jobs. All streams, policies, timeouts, checks and analysis remain unchanged.

* Standby requested for 9109 during setup.
* Standby requested for 9112 during setup.
