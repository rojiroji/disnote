@echo off
setlocal

rem GUIとPythonエンジンをまとめ、一般公開向けZIPを作成する。
cd /d "%~dp0"

if /I "%~1"=="--assemble-only" goto assemble

call build_python_win.bat
if errorlevel 1 exit /b 1

call build_gui_win.bat
if errorlevel 1 exit /b 1

:assemble
set "RELEASE_ROOT=build\release"
set "RELEASE_DIR=%RELEASE_ROOT%\DisNOTE"
set "RELEASE_ZIP=%RELEASE_ROOT%\DisNOTE-win32-x64.zip"

if exist "%RELEASE_DIR%" rmdir /s /q "%RELEASE_DIR%"
mkdir "%RELEASE_DIR%"

rem Electron本体をコピーする。
xcopy /E /I /Y /Q "build\gui\DisNOTE-win32-x64\*" "%RELEASE_DIR%\"
if errorlevel 1 exit /b 1

rem Pythonエンジンをonedir形式のまま配置する。
xcopy /E /I /Y /Q "build\python\DisNOTEEngine" "%RELEASE_DIR%\engine"
if errorlevel 1 exit /b 1

rem Pythonエンジンがカレントディレクトリから読み込む成果物テンプレートを配置する。
if not exist "%RELEASE_DIR%\src" mkdir "%RELEASE_DIR%\src"
copy /Y "src\index.html" "%RELEASE_DIR%\src\index.html" >nul
xcopy /E /I /Y /Q "src\htmlfiles" "%RELEASE_DIR%\src\htmlfiles"

rem GUIがカレントディレクトリから読み込む辞書とYMM4テンプレートを配置する。
if not exist "%RELEASE_DIR%\dict" mkdir "%RELEASE_DIR%\dict"
if exist "src\DisNOTE_GUI\dict" xcopy /E /I /Y /Q "src\DisNOTE_GUI\dict" "%RELEASE_DIR%\dict"
if exist "src\DisNOTE_GUI\ymm4template" xcopy /E /I /Y /Q "src\DisNOTE_GUI\ymm4template" "%RELEASE_DIR%\ymm4template"

rem FFmpegは同梱せず、ユーザーが配置できる空フォルダーと説明を作成する。
if not exist "%RELEASE_DIR%\ffmpeg" mkdir "%RELEASE_DIR%\ffmpeg"
echo ffmpeg.exe と ffprobe.exe をこのフォルダーへ配置してください。> "%RELEASE_DIR%\ffmpeg\README.txt"
echo 取得したFFmpegのライセンス文書も保管してください。>> "%RELEASE_DIR%\ffmpeg\README.txt"

rem 開発用設定をリリース用設定へ置き換える。
copy /Y "src\DisNOTE_GUI\env.release.json" "%RELEASE_DIR%\resources\app\env.json" >nul
if errorlevel 1 exit /b 1

copy /Y "Readme.txt" "%RELEASE_DIR%\Readme.txt" >nul
if exist "src\DisNOTE_GUI\gui_licenses.txt" copy /Y "src\DisNOTE_GUI\gui_licenses.txt" "%RELEASE_DIR%\gui_licenses.txt" >nul
if exist "src\DisNOTE_GUI\licenses_list.txt" copy /Y "src\DisNOTE_GUI\licenses_list.txt" "%RELEASE_DIR%\licenses_list.txt" >nul

if exist "%RELEASE_ZIP%" del /Q "%RELEASE_ZIP%"
tar.exe -a -c -f "%RELEASE_ZIP%" -C "%RELEASE_ROOT%" "DisNOTE"
if errorlevel 1 exit /b 1

echo 一般公開用ZIPを作成しました: %RELEASE_ZIP%
exit /b 0
