@echo off
rem LiveSeat demo: server (40% simulated UDP loss) + two graphical clients.
cd /d "%~dp0"
start "LiveSeat server" cmd /k python server\server.py --loss 0.4
timeout /t 2 >nul
start "LiveSeat - anna" python client\gui_client.py anna
start "LiveSeat - irene" python client\gui_client.py irene
