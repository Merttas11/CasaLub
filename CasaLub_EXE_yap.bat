@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo CasaLub hazirlaniyor, birkac dakika surebilir...
python -m pip install --upgrade pywebview pillow pyinstaller || goto hata
python CasaLub.py --simge || goto hata
taskkill /im Bayhub.exe /f >nul 2>&1
taskkill /im CasaLub.exe /f >nul 2>&1
python -m PyInstaller --noconfirm --clean --onefile --noconsole --name CasaLub --icon CasaLub.ico --collect-all webview --collect-all clr_loader --collect-all pythonnet CasaLub.py || goto hata
start "" "dist\CasaLub.exe"
echo Hazir! dist klasorundeki CasaLub.exe
pause
exit /b
:hata
echo Bir hata oldu. Bu pencerenin ekran goruntusunu at.
pause
