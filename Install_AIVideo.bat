@echo off
cd /d "%~dp0"
echo ================================================================
echo  Install the LOCAL AI VIDEO engine (LTX-Video) on your RTX card
echo ================================================================
echo  This will download the LTX-Video model from huggingface.co/Lightricks/LTX-Video
echo  into D:\SuperAI\data\vidmodels\ltx  - the size is NOT known to me, expect roughly 10 to 30 GB.
echo  Check free space on D: first. It also updates the diffusers library (a newer version is needed).
echo  Licence: LTX-Video open-weights licence (read it on the model page before commercial use).
echo  Free to run, works offline afterwards.
echo.
set /p OK=Download now? (y/n): 
if /i not "%OK%"=="y" exit /b
set PY=python
if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe
%PY% -m pip install --upgrade diffusers transformers accelerate safetensors huggingface_hub sentencepiece imageio imageio-ffmpeg
%PY% -c "from huggingface_hub import snapshot_download; snapshot_download('Lightricks/LTX-Video', local_dir=r'data\vidmodels\ltx', ignore_patterns=['ltx-video-*','*.mp4','*.gif','*.png'])"
echo.
if exist data\vidmodels\ltx\model_index.json (echo DONE - restart SuperAI and ask: make an AI video of a waterfall in a green forest with a hiker walking) else (echo Something failed - send Claude the red text above.)
pause
