@echo off
rem Constellation screenshot runs (8 runs, about 7 minutes).
cd /d C:\Users\youss\Desktop\PLUTO
call C:\Users\youss\radioconda\Scripts\activate.bat C:\Users\youss\radioconda
set RUN_SECONDS=50
python run_pluto.py SHOTS > runs\runner_shots.log 2>&1
