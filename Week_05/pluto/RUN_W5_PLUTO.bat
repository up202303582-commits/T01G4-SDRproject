@echo off
rem Week 5 experiments on the PlutoSDR (25 runs, about 22 minutes).
cd /d C:\Users\youss\Desktop\PLUTO
call C:\Users\youss\radioconda\Scripts\activate.bat C:\Users\youss\radioconda
set RUN_SECONDS=50
python run_pluto.py W5 > runs\runner_w5.log 2>&1
