@echo off
rem Week 8 on the PlutoSDR with the team master: live run with Wireshark (about 4 min), then all sweeps (about 18 min).
cd /d C:\Users\youss\Desktop\PLUTO
call C:\Users\youss\radioconda\Scripts\activate.bat C:\Users\youss\radioconda
call grcc master_w8.grc -o . > runs\grcc_w8b.log 2>&1
python run_w8b.py LIVE > runs\runner_w8b_live.log 2>&1
set RUN_SECONDS=45
python run_w8b.py SWEEP > runs\runner_w8b_sweep.log 2>&1
