@echo off
cd /d "%~dp0"

src\.venv\Scripts\python.exe -m pip install --upgrade pip > stdout.txt
if errorlevel 1 exit /b 1
src\.venv\Scripts\python.exe -m pip install ffmpeg-python mutagen requests faster-whisper==1.2.1 av==18.1.0 python-dateutil janome==0.5.0 > stdout.txt
if errorlevel 1 exit /b 1
rem GPU(CUDA 12.6)版のtorch。faster-whisper(ctranslate2)が必要とするCUDA 12系のライブラリも含まれる
src\.venv\Scripts\python.exe -m pip install torch==2.14.1 --index-url https://download.pytorch.org/whl/cu126 --extra-index-url https://pypi.org/simple >> stdout.txt
if errorlevel 1 exit /b 1

src\.venv\Scripts\python.exe src\all.py %*
exit /b %errorlevel%
