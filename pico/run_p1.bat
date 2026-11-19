@echo off
rem tiny_nfc stage P1: Pico 2 W loopback regression (jumpers GP10->GP2, GP4->GP13)
rem usage: run_p1.bat [--port COM5]
cd /d "%~dp0"
python -c "import serial" 2>nul || python -m pip install --quiet pyserial
python host.py p1 %*
if errorlevel 1 (echo. & echo P1 FAILED - see output above) else (echo. & echo P1 PASSED)
pause
