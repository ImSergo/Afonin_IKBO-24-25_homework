@echo off
setlocal
pushd "%~dp0" || exit /b 1
if /i "%~1"=="test" (
    python -m unittest discover -s tests -v
) else (
    python -m src %*
)
set "result=%errorlevel%"
popd
exit /b %result%
