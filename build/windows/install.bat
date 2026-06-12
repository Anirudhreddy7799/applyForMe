@echo off
setlocal EnableDelayedExpansion
title ApplyForMe — Windows Installer

echo.
echo =====================================================
echo          ApplyForMe -- Windows Installer
echo =====================================================
echo.

:: ── 1. Check Python ──────────────────────────────────────────────────────────
echo [1/6] Checking Python installation...
python --version >nul 2>&1
if errorlevel 1 (
    echo.
    echo ERROR: Python not found in PATH.
    echo.
    echo Please install Python 3.10+ from https://www.python.org/downloads/
    echo Make sure to check "Add Python to PATH" during installation.
    echo.
    pause
    exit /b 1
)

for /f "tokens=2 delims= " %%V in ('python --version 2^>^&1') do set PY_VER=%%V
echo   Found Python %PY_VER%

:: Check minimum version (3.9)
for /f "tokens=1,2 delims=." %%A in ("%PY_VER%") do (
    set PY_MAJOR=%%A
    set PY_MINOR=%%B
)
if %PY_MAJOR% LSS 3 (
    echo ERROR: Python 3.9 or newer required.
    pause
    exit /b 1
)
if %PY_MAJOR% EQU 3 (
    if %PY_MINOR% LSS 9 (
        echo ERROR: Python 3.9 or newer required. Found %PY_VER%
        pause
        exit /b 1
    )
)

:: ── 2. Set install directory ─────────────────────────────────────────────────
set INSTALL_DIR=%USERPROFILE%\ApplyForMe
set VENV_DIR=%INSTALL_DIR%\venv
set DESKTOP=%USERPROFILE%\Desktop

echo.
echo [2/6] Installing to %INSTALL_DIR%...

:: Determine source directory (two levels up from build\windows\)
set SCRIPT_DIR=%~dp0
for %%I in ("%SCRIPT_DIR%\..\..") do set SOURCE_DIR=%%~fI

:: Backup user data if updating
if exist "%INSTALL_DIR%\config\config.yaml" (
    echo   Existing installation found -- preserving user config...
    copy /y "%INSTALL_DIR%\config\config.yaml" "%TEMP%\applyforme_config_backup.yaml" >nul 2>&1
)
if exist "%INSTALL_DIR%\data\applications.db" (
    copy /y "%INSTALL_DIR%\data\applications.db" "%TEMP%\applyforme_db_backup.db" >nul 2>&1
)

:: Copy source files using xcopy
if not exist "%INSTALL_DIR%" mkdir "%INSTALL_DIR%"

xcopy "%SOURCE_DIR%\*" "%INSTALL_DIR%\" /E /Y /I /Q ^
    /EXCLUDE:"%SCRIPT_DIR%\xcopy_exclude.txt" >nul

:: Write xcopy exclusion file
echo venv\> "%SCRIPT_DIR%\xcopy_exclude.txt"
echo dist\>> "%SCRIPT_DIR%\xcopy_exclude.txt"
echo build\>> "%SCRIPT_DIR%\xcopy_exclude.txt"
echo .git\>> "%SCRIPT_DIR%\xcopy_exclude.txt"
echo __pycache__\>> "%SCRIPT_DIR%\xcopy_exclude.txt"
echo *.pyc>> "%SCRIPT_DIR%\xcopy_exclude.txt"
echo data\applications.db>> "%SCRIPT_DIR%\xcopy_exclude.txt"
echo data\sessions\>> "%SCRIPT_DIR%\xcopy_exclude.txt"

:: Re-run xcopy with exclusions now that the file exists
xcopy "%SOURCE_DIR%\*" "%INSTALL_DIR%\" /E /Y /I /Q /EXCLUDE:"%SCRIPT_DIR%\xcopy_exclude.txt" >nul

:: Restore user data
if exist "%TEMP%\applyforme_config_backup.yaml" (
    copy /y "%TEMP%\applyforme_config_backup.yaml" "%INSTALL_DIR%\config\config.yaml" >nul 2>&1
    del "%TEMP%\applyforme_config_backup.yaml" >nul 2>&1
    echo   User config preserved.
)
if exist "%TEMP%\applyforme_db_backup.db" (
    copy /y "%TEMP%\applyforme_db_backup.db" "%INSTALL_DIR%\data\applications.db" >nul 2>&1
    del "%TEMP%\applyforme_db_backup.db" >nul 2>&1
    echo   Database preserved.
)

:: Ensure required directories exist
if not exist "%INSTALL_DIR%\data" mkdir "%INSTALL_DIR%\data"
if not exist "%INSTALL_DIR%\data\sessions" mkdir "%INSTALL_DIR%\data\sessions"
if not exist "%INSTALL_DIR%\config" mkdir "%INSTALL_DIR%\config"
if not exist "%INSTALL_DIR%\resumes" mkdir "%INSTALL_DIR%\resumes"
if not exist "%INSTALL_DIR%\logs" mkdir "%INSTALL_DIR%\logs"

echo   Files copied.

:: ── 3. Create virtual environment ────────────────────────────────────────────
echo.
echo [3/6] Creating virtual environment...

if not exist "%VENV_DIR%" (
    python -m venv "%VENV_DIR%"
    echo   Virtual environment created.
) else (
    echo   Virtual environment already exists -- skipping.
)

:: ── 4. Install dependencies ──────────────────────────────────────────────────
echo.
echo [4/6] Installing Python dependencies...

"%VENV_DIR%\Scripts\pip.exe" install --upgrade pip --quiet

if exist "%INSTALL_DIR%\requirements.txt" (
    "%VENV_DIR%\Scripts\pip.exe" install -r "%INSTALL_DIR%\requirements.txt" --quiet
    echo   Dependencies installed from requirements.txt
) else (
    echo   requirements.txt not found -- installing core packages...
    "%VENV_DIR%\Scripts\pip.exe" install --quiet flask playwright pyyaml anthropic python-dotenv
)

:: ── 5. Install Playwright Chromium ───────────────────────────────────────────
echo.
echo [5/6] Installing Playwright Chromium browser...
"%VENV_DIR%\Scripts\python.exe" -m playwright install chromium
echo   Playwright Chromium installed.

:: ── 6. Create default config ─────────────────────────────────────────────────
if not exist "%INSTALL_DIR%\config\config.yaml" (
    echo.
    echo Creating default config file...
    (
        echo personal:
        echo   first_name: ""
        echo   last_name: ""
        echo   email: ""
        echo   phone: ""
        echo   linkedin_url: ""
        echo   github_url: ""
        echo   location:
        echo     city: ""
        echo     state: ""
        echo     zip: ""
        echo     country: USA
        echo   authorized_to_work: true
        echo   require_sponsorship: false
        echo.
        echo claude_api_key: ""
        echo cover_letter_template: ""
        echo.
        echo answers:
        echo   years_experience: "8"
        echo   highest_education: "Bachelor's"
        echo   field_of_study: "Computer Science"
        echo   desired_hourly_rate: "85"
        echo   current_employer: "Self-employed"
        echo   start_availability: "Immediately"
        echo.
        echo criteria:
        echo   min_hourly_rate: 65
        echo   max_hourly_rate: 200
        echo   excluded_keywords:
        echo     - "W2 only"
        echo     - "No C2C"
        echo     - "No corp-to-corp"
        echo     - "Security clearance required"
        echo     - "TS/SCI"
        echo.
        echo profiles:
        echo   frontend:
        echo     enabled: true
        echo     resume_path: ""
        echo     search_queries:
        echo       - "React developer C2C remote"
        echo       - "Frontend engineer contract"
        echo   backend:
        echo     enabled: true
        echo     resume_path: ""
        echo     search_queries:
        echo       - "Node.js backend developer C2C"
        echo       - "Python backend engineer remote"
        echo   fullstack:
        echo     enabled: true
        echo     resume_path: ""
        echo     search_queries:
        echo       - "Full stack developer C2C"
        echo       - "Full-stack engineer remote contract"
        echo.
        echo portals:
        echo   dice:
        echo     enabled: true
        echo     username: ""
        echo     password: ""
        echo   indeed:
        echo     enabled: false
        echo     username: ""
        echo     password: ""
        echo   ziprecruiter:
        echo     enabled: false
        echo     username: ""
        echo     password: ""
        echo   glassdoor:
        echo     enabled: false
        echo     username: ""
        echo     password: ""
        echo   techfetch:
        echo     enabled: false
        echo     username: ""
        echo     password: ""
        echo   monster:
        echo     enabled: false
        echo     username: ""
        echo     password: ""
        echo   careerbuilder:
        echo     enabled: false
        echo     username: ""
        echo     password: ""
        echo.
        echo email:
        echo   gmail_address: ""
        echo   gmail_app_password: ""
        echo.
        echo settings:
        echo   headless: true
        echo   dry_run: true
        echo   max_jobs_per_run: 100
        echo   max_jobs_per_portal: 30
        echo   delay_min_seconds: 3
        echo   delay_max_seconds: 8
        echo   skip_already_applied: true
        echo   log_level: INFO
    ) > "%INSTALL_DIR%\config\config.yaml"
    echo   Default config created.
)

:: ── 7. Create launcher batch file ────────────────────────────────────────────
echo.
echo [6/6] Creating launcher and desktop shortcut...

set LAUNCHER=%INSTALL_DIR%\ApplyForMe.bat
(
    echo @echo off
    echo title ApplyForMe Dashboard
    echo cd /d "%INSTALL_DIR%"
    echo.
    echo echo.
    echo echo Starting ApplyForMe dashboard...
    echo echo Opening http://localhost:5000 in your browser.
    echo echo Close this window to stop the dashboard.
    echo echo.
    echo.
    echo :: Open browser after 2 seconds
    echo start "" /b cmd /c "ping 127.0.0.1 -n 3 ^>nul ^&^& start http://localhost:5000"
    echo.
    echo :: Start Flask dashboard
    echo "%VENV_DIR%\Scripts\python.exe" -c "from src.web.app import create_app; app = create_app(); app.run(host='0.0.0.0', port=5000, debug=False)"
    echo pause
) > "%LAUNCHER%"

:: Create desktop shortcut via VBScript
set SHORTCUT_VBS=%TEMP%\create_applyforme_shortcut.vbs
(
    echo Set oWS = WScript.CreateObject^("WScript.Shell"^)
    echo sLinkFile = "%DESKTOP%\ApplyForMe.lnk"
    echo Set oLink = oWS.CreateShortcut^(sLinkFile^)
    echo oLink.TargetPath = "%LAUNCHER%"
    echo oLink.WorkingDirectory = "%INSTALL_DIR%"
    echo oLink.Description = "ApplyForMe — Job Application Bot Dashboard"
    echo oLink.WindowStyle = 1
    echo oLink.Save
    echo WScript.Echo "Shortcut created: " ^& sLinkFile
) > "%SHORTCUT_VBS%"

cscript //nologo "%SHORTCUT_VBS%"
del "%SHORTCUT_VBS%" >nul 2>&1

echo.
echo =====================================================
echo            Installation Complete!
echo =====================================================
echo.
echo  Installed to:   %INSTALL_DIR%
echo  Desktop link:   ApplyForMe.lnk
echo  Launcher:       %LAUNCHER%
echo.
echo  NEXT STEPS:
echo  1. Double-click ApplyForMe on your Desktop
echo  2. Go to Config and fill in your personal info
echo  3. Add resume paths for each profile
echo  4. Enable Dice portal and enter credentials
echo  5. Go to Run Bot, enable Dry Run, click Start
echo.
echo =====================================================
echo.

set /p OPEN_NOW="Open dashboard now? [Y/n]: "
if /i "!OPEN_NOW!"=="" set OPEN_NOW=Y
if /i "!OPEN_NOW!"=="Y" (
    start "" "%LAUNCHER%"
)

pause
endlocal
