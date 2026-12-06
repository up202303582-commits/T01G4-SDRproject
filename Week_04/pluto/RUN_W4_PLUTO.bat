@echo off
rem Runs all Week 4 experiments on the PlutoSDR (about 28 minutes).
cd /d C:\Users\youss\Desktop\PLUTO
call C:\Users\youss\radioconda\Scripts\activate.bat C:\Users\youss\radioconda
iio_info -s > runs\pluto_uri.txt 2>&1
python run_pluto.py W4 > runs\runner.log 2>&1
echo done >> runs\runner.log
