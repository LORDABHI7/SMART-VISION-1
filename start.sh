#!/bin/bash

cleanup_port() {
  local port=$1
  local pids=$(lsof -t -i:$port 2>/dev/null)
  if [ ! -z "$pids" ]; then
    echo "Port $port is currently in use. Stopping active process (PIDs: $pids)..."
    kill -9 $pids 2>/dev/null
  fi
}

echo "=== Smart Vision Flow Rate Analyzer Startup ==="

cleanup_port 8000
cleanup_port 5173

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "Starting backend server..."
cd "$ROOT_DIR/backend"
./venv/bin/python3 -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload &
BACKEND_PID=$!

echo "Starting frontend server..."
cd "$ROOT_DIR/frontend"
npm run dev &
FRONTEND_PID=$!

cleanup_servers() {
  echo -e "\nStopping both servers..."
  kill $BACKEND_PID 2>/dev/null
  kill $FRONTEND_PID 2>/dev/null
  exit 0
}

trap cleanup_servers SIGINT SIGTERM

echo "==============================================="
echo "Application running! Open http://localhost:5173"
echo "Press Ctrl+C to stop both servers."
echo "==============================================="

wait
