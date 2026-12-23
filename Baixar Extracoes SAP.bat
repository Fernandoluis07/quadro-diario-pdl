@echo off
chcp 65001 >nul
rem Baixa MB51, MB25 e ZMM028 do SAP (ja aberto e logado) e substitui as planilhas da 03. Bases.
rem Motor: backend\extrair_sap.py
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
python -m backend.extrair_sap %*
echo.
pause
