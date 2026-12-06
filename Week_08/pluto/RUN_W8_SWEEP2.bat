@echo off
rem Week 8 extra sweep: repeats of the gain and threshold runs (about 9 min).
cd /d C:\Users\youss\Desktop\PLUTO
call C:\Users\youss\radioconda\Scripts\activate.bat C:\Users\youss\radioconda
set RUN_SECONDS=45
python run_w8b.py SWEEP2 > runs\runner_w8b_sweep2.log 2>&1
