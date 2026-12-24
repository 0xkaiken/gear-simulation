@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run setup.bat first.
  pause
  exit /b 1
)
if not exist rings (
  ".venv\Scripts\python.exe" -m ringsim.run_calibrate new rings\R1 --case case.json
  echo.
  echo Fill in rings\R1\case.json and rings\R1\measurements.csv, copy the folder for more rings, then run this again.
  pause
  exit /b 0
)
".venv\Scripts\python.exe" -m ringsim.run_calibrate check rings
echo.
echo The fit runs the model many times and can take several hours. It can be stopped and started again.
choice /m "Start the fit now"
if errorlevel 2 exit /b 0
".venv\Scripts\python.exe" -m ringsim.run_calibrate fit rings --out calibration.json
pause
