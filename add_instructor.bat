@echo off
cd /d "%~dp0"
set /p NAME=Instructor username: 
python manage.py instructor %NAME%
pause
