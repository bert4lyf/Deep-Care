@echo off
cd /d "C:\Users\ADMIN\Documents\deepcare_offline"
git config --global --add safe.directory C:/Users/ADMIN/Documents/deepcare_offline
for /f %%i in ('git rev-parse --abbrev-ref HEAD') do set BRANCH=%%i
echo Current branch: %BRANCH%
git push origin %BRANCH% -v
