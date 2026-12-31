@echo off
setlocal

rem ElectronのWindows x64版を配布用ディレクトリへ作成する。
cd /d "%~dp0"

if exist "build\gui\DisNOTE-win32-x64" rmdir /s /q "build\gui\DisNOTE-win32-x64"

if not exist "src\DisNOTE_GUI\node_modules\.bin\electron-packager.cmd" (
    echo Electronの依存関係をインストールします。
    pushd "src\DisNOTE_GUI"
    call npm ci
    if errorlevel 1 exit /b 1
    popd
)

pushd "src\DisNOTE_GUI"
call npm run build_win
if errorlevel 1 (
    popd
    exit /b 1
)
popd

if not exist "build\gui\DisNOTE-win32-x64\DisNOTE.exe" (
    echo GUIのビルド結果が見つかりません。
    exit /b 1
)

echo GUIのビルドが完了しました。
exit /b 0
