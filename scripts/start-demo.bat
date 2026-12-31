@echo off
"%~dp0..\backend\.venv\Scripts\python.exe" -u "%~dp0demo.py" start %*
exit /b %ERRORLEVEL%
