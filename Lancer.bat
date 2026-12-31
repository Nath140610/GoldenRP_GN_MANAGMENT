@echo off
chcp 65001 >nul
title Hierarchie GN
cd /d "%~dp0"
if not exist .venv\ok (
  echo Installation, une seule fois...
  py -3 -m venv .venv || goto fin
  .venv\Scripts\python -m pip install -q -r requirements.txt || goto fin
  echo ok> .venv\ok
)
.venv\Scripts\python bot.py %*
:fin
pause
