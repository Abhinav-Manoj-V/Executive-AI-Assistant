@echo off
"%~dp0..\backend\.venv\Scripts\python.exe" -u "%~dp0demo.py" health %*
exit /b %ERRORLEVEL%
