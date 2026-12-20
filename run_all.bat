@echo off
cd /d "%~dp0"
where mongosh >nul 2>nul || (echo mongosh is not installed or not on PATH. & pause & exit /b 1)
mongosh --quiet --file mongo\01_setup_and_load.js
mongosh --quiet --file mongo\02_validation_checks.js
mongosh --quiet --file mongo\03_queries.js
echo Outputs saved in the outputs folder.
pause
