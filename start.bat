@echo off
setlocal EnableDelayedExpansion
chcp 65001 >nul
pushd "%~dp0"

:MENU
cls
echo ========================================================
echo   ROBOTICS LEARNING - TRINH KHOI CHAY PYTHON BRIDGE
echo ========================================================
echo.
echo Cac bai hoc co Python Bridge:
echo.

set "count=0"
for /d %%D in (lesson-*) do (
    if exist "%%D\bridge\app.py" (
        set /a count+=1
        set "proj[!count!]=%%D"
        set "status=Chua cai .venv"
        if exist "%%D\bridge\.venv\Scripts\python.exe" set "status=San sang"
        echo   [!count!] %%D   ^(!status!^)
    )
)

if %count%==0 (
    echo   Khong tim thay lesson nao co bridge\app.py!
    pause
    goto :EOF
)

echo.
echo   [0] Thoat
echo ========================================================
set "choice="
set /p "choice=Chon so bai muon chay (1-%count%): "

if "%choice%"=="0" goto :EOF
if "%choice%"=="" goto MENU

set "selected=!proj[%choice%]!"
if not defined selected (
    echo.
    echo Lua chon khong hop le. Nhan phim bat ky de chon lai...
    pause >nul
    goto MENU
)

echo.
echo Da chon: %selected%
echo --------------------------------------------------------
pushd "%selected%\bridge"

if not exist ".env" (
    if exist ".env.example" (
        copy /Y ".env.example" ".env" >nul
        echo [INFO] Da tao file .env tu .env.example
    )
)

if not exist ".venv\Scripts\python.exe" (
    echo [INFO] Chua co .venv, dang tao moi va cai thu vien...
    python -m venv .venv
    if errorlevel 1 (
        echo [LOI] Khong tao duoc .venv. Kiem tra lai Python!
        popd
        pause
        goto MENU
    )
    ".venv\Scripts\pip.exe" install -r requirements.txt
    if errorlevel 1 (
        echo [LOI] Cai thu vien that bai!
        popd
        pause
        goto MENU
    )
)

echo.
echo [LUU Y] Hay dam bao ban da chay Wokwi Simulator cho %selected% truoc!
echo [WEB]   Mo trinh duyet tai: http://localhost:5000
echo --------------------------------------------------------
echo.
".venv\Scripts\python.exe" app.py

echo.
echo Ung dung da dung. Nhan phim bat ky de quay lai menu...
pause >nul
popd
goto MENU
