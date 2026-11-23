@echo off
chcp 65001 >nul
title 日内网格信号工具
cd /d "%~dp0"
echo ================================================
echo   日内网格信号  ETF 513520 日经
echo   格距 1.5%   5份资金   14:55 强平
echo ================================================
echo.
python grid_tool.py %1
echo.
echo 程序已退出，按任意键关闭窗口
pause >nul
