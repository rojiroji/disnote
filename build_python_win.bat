@echo off
setlocal

rem PythonエンジンをPyInstallerのonedir形式で作成する。
cd /d "%~dp0"

set "PYTHON=src\.venv\Scripts\python.exe"
if not exist "%PYTHON%" (
    echo Python仮想環境が見つかりません: %PYTHON%
    echo 先にsrc\.venvへビルドに必要な依存関係をインストールしてください。
    exit /b 1
)

"%PYTHON%" -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
    echo PyInstallerをビルド環境へインストールします。
    "%PYTHON%" -m pip install "PyInstaller>=6,<7"
    if errorlevel 1 exit /b 1
)

if exist "build\python" rmdir /s /q "build\python"
if exist "build\pyinstaller" rmdir /s /q "build\pyinstaller"

"%PYTHON%" -m PyInstaller all.spec --noconfirm --clean --distpath "build\python" --workpath "build\pyinstaller"
if errorlevel 1 exit /b 1

if not exist "build\python\DisNOTEEngine\DisNOTEEngine.exe" (
    echo Pythonエンジンのビルド結果が見つかりません。
    exit /b 1
)

echo Pythonエンジンのビルドが完了しました。
exit /b 0
