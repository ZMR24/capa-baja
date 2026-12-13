@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Capa Baja - motor (NO CERRAR)
python capabaja_motor.py
pause
