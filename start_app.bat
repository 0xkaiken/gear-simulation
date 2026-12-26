@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  where py >nul 2>nul
  if errorlevel 1 (
    echo Python was not found. Install Python 3.10 or newer from python.org, then run this again.
    pause
    exit /b 1
  )
  echo First start: installing. This can take several minutes.
  py -3 -m venv .venv
)
".venv\Scripts\python.exe" -c "import ringsim, pypardiso, streamlit, altair, reportlab, openpyxl, pypdfium2, ezdxf, win32com.client" >nul 2>nul
if errorlevel 1 (
  echo Installing missing packages. This is needed once.
  ".venv\Scripts\python.exe" -m pip install -e . -r app\requirements.txt
  if errorlevel 1 (
    echo Setup failed. See the message above.
    pause
    exit /b 1
  )
)
echo The simulation opens in the browser. Close this window to end it.
".venv\Scripts\python.exe" -m streamlit run app\main.py
if errorlevel 1 pause
