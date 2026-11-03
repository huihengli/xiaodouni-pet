@echo off
rem 把桌宠打包成单个 exe，输出到 dist\小豆泥桌宠.exe
cd /d "%~dp0.."
python -m PyInstaller --noconfirm --onefile --windowed --name 小豆泥桌宠 --icon icon.ico --add-data "frames;frames" --exclude-module numpy --exclude-module scipy desktop_pet.py
