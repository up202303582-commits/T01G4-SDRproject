@echo off
rem Repeats the first 10 Week 4 Pluto runs (they failed because the Pluto USB address had changed).
cd /d C:\Users\youss\Desktop\PLUTO
call C:\Users\youss\radioconda\Scripts\activate.bat C:\Users\youss\radioconda
python run_pluto.py REDO > runs\runner_redo.log 2>&1
