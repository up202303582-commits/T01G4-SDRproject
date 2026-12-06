@echo off
rem 3 missing constellation shots (about 4 minutes).
cd /d C:\Users\youss\Desktop\PLUTO
call C:\Users\youss\radioconda\Scripts\activate.bat C:\Users\youss\radioconda
set RUN_SECONDS=75
python run_pluto.py SHOTS2 > runs\runner_shots2.log 2>&1
