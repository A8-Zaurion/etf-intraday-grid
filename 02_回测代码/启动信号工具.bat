@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 纳指ETF 日内信号
python signal_tool.py %1
pause
