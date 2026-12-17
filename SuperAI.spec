# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files
from PyInstaller.utils.hooks import collect_submodules
from PyInstaller.utils.hooks import collect_all

datas = [('assets', 'assets')]
binaries = []
hiddenimports = ['ddgs', 'feedparser', 'win32com.client', 'pythoncom', 'send2trash', 'pynput.keyboard._win32', 'pynput.mouse._win32', 'edge_tts', 'tools.files', 'tools.data', 'tools.web', 'tools.computer', 'tools.system', 'tools.email_tools', 'tools.office', 'tools.coding', 'tools.market', 'tools.market_pro', 'tools.helpdesk', 'tools.ticket_inbox', 'tools.geo', 'tools.inventory', 'tools.monitor', 'tools.checklists', 'tools.cloud_backup', 'ui.speaker', 'PySide6.QtTextToSpeech', 'ui.it_tabs', 'tools.scripts', 'tools.m365', 'tools.jobs', 'tools.journal', 'tools.backtest', 'tools.notify', 'tools.daily', 'tools.phone_sync', 'tools.telegram_bridge', 'ui.it_window', 'ui.career_window', 'ui.history_window', 'core.history', 'tools.tutor', 'memory.tools', 'pypdf', 'docx', 'pptx', 'cv2']
datas += collect_data_files('trafilatura')
datas += collect_data_files('justext')
datas += collect_data_files('certifi')
datas += collect_data_files('tzdata')
datas += collect_data_files('docx')
datas += collect_data_files('pptx')
hiddenimports += collect_submodules('tools')
hiddenimports += collect_submodules('memory')
hiddenimports += collect_submodules('vision')
hiddenimports += collect_submodules('core')
hiddenimports += collect_submodules('ui')
tmp_ret = collect_all('rapidocr_onnxruntime')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('pywinauto')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('pyqtgraph')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('MetaTrader5')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('duckdb')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('yfinance')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('edge_tts')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='SuperAI',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['assets/icon.ico'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='SuperAI',
)
