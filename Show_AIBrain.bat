@echo off
cd /d "%~dp0"
echo What is inside aibrain (saved to aibrain\CURRENT_BRAIN.txt) ...
echo ===== RECIPE (Modelfile) as Ollama has it ===== > aibrain\CURRENT_BRAIN.txt
ollama show aibrain --modelfile >> aibrain\CURRENT_BRAIN.txt 2>&1
echo. >> aibrain\CURRENT_BRAIN.txt
echo ===== MODEL INFO (size, type, context) ===== >> aibrain\CURRENT_BRAIN.txt
ollama show aibrain >> aibrain\CURRENT_BRAIN.txt 2>&1
notepad aibrain\CURRENT_BRAIN.txt
