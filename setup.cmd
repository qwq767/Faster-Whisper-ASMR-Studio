@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
py -3.14 -I -B -X utf8 tools\setup.py
set rc=%errorlevel%
popd
if not "%rc%"=="0" pause
exit /b %rc%
