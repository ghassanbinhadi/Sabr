@echo off
cd /d "%~dp0"
if not exist .env copy .env.example .env >nul
echo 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
notepad .env
