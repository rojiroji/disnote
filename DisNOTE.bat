cd /d %~dp0

if not exist src\.venv\Scripts\python.exe py -3.12 -m venv src\.venv

src\.venv\Scripts\python.exe -m pip install --upgrade pip > stdout.txt
src\.venv\Scripts\python.exe -m pip install mutagen requests faster-whisper==1.2.1 av==18.1.0 python-dateutil janome==0.5.0 > stdout.txt
rem GPU(CUDA 12.6)版のtorch。faster-whisper(ctranslate2)が必要とするCUDA 12系のライブラリも含まれる
src\.venv\Scripts\python.exe -m pip install torch==2.14.1 --index-url https://download.pytorch.org/whl/cu126 --extra-index-url https://pypi.org/simple >> stdout.txt
rem src\.venv\Scripts\python.exe -m pip install git+https://github.com/openai/whisper.git > stdout.txt
src\.venv\Scripts\python.exe -m pip freeze > freeze_develop.txt

src\.venv\Scripts\python.exe src/all.py --files %* 2> stderr.txt
PAUSE