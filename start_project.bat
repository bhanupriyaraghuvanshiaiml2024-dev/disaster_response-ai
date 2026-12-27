@echo off
echo Starting AI Disaster Response Backend...
start "FastAPI Backend" cmd /k "cd /d C:\Users\Rimjhim\disaster-response-ai && call venv\Scripts\activate && uvicorn backend.main:app --reload --port 8000"

timeout /t 3 /nobreak > nul

echo Starting React Control Room Frontend...
start "React Frontend" cmd /k "cd /d C:\Users\Rimjhim\disaster-response-ai\frontend && npm run dev"
timeout /t 3 /nobreak > nul
start http://localhost:5173