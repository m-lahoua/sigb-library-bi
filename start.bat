@echo off
echo ================================================
echo   SIGB - Library Management System
echo ================================================
echo.

REM Check if database exists, if not run ETL
IF NOT EXIST "db\sigb.db" (
    echo [!] Database not found. Running ETL integration scripts...
    python scripts\etl_run.py
    echo.
)

echo [*] Starting Flask web application...
echo [*] Open your browser at: http://127.0.0.1:5000
echo [*] Press Ctrl+C to stop the server.
echo.
python app\app.py
