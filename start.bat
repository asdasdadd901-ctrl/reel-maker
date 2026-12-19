@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === فحص المتطلبات ===
python reel.py check
echo.
echo === بناء فيديو التجربة ===
python reel.py demo --fast
echo.
if exist "projects\demo\out" start "" "projects\demo\out"
pause
