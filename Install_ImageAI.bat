@echo off
cd /d "%~dp0"
echo ================================================================
echo  Install the LOCAL picture engine (text -> picture) on your RTX card
echo ================================================================
echo  This will download: PyTorch with CUDA (about 3 GB) + Stable Diffusion XL (about 7 GB).
echo  Free to use, runs offline afterwards. Stable Diffusion XL licence: CreativeML OpenRAIL++-M
echo  (read it at huggingface.co/stabilityai/stable-diffusion-xl-base-1.0 if you plan to sell pictures).
echo.
set /p OK=Download now? (y/n): 
if /i not "%OK%"=="y" exit /b
set PY=python
if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe
%PY% -m pip install --upgrade pip
%PY% -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu128
%PY% -m pip install diffusers transformers accelerate safetensors huggingface_hub
%PY% -c "from huggingface_hub import snapshot_download; snapshot_download('stabilityai/stable-diffusion-xl-base-1.0', local_dir=r'data\imgmodels\sdxl', allow_patterns=['model_index.json','scheduler/*','tokenizer/*','tokenizer_2/*','text_encoder/*.fp16.safetensors','text_encoder/config.json','text_encoder_2/*.fp16.safetensors','text_encoder_2/config.json','unet/*.fp16.safetensors','unet/config.json','vae/*.fp16.safetensors','vae/config.json'])"
echo.
if exist data\imgmodels\sdxl\model_index.json (echo DONE - restart SuperAI and ask: make a picture of the Burj Khalifa) else (echo Something failed - send Claude the red text above.)
pause
