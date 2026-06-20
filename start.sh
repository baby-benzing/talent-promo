#!/bin/bash
# Quick start script for running all services

set -e

PROJECT_DIR="/Users/pmv/tech/talent-promo"
API_DIR="$PROJECT_DIR/apps/api"
WEB_DIR="$PROJECT_DIR/apps/web"
cd "$PROJECT_DIR"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo "╔════════════════════════════════════════════════════════════╗"
echo "║   Research Agent - Service Startup                         ║"
echo "╚════════════════════════════════════════════════════════════╝"
echo ""

# Check if .env exists
if [ ! -f ".env" ]; then
    echo -e "${RED}❌ .env file not found!${NC}"
    echo ""
    echo "Copy the example and add your OpenAI API key:"
    echo "  cp apps/api/.env.example .env"
    echo "  # Then edit .env and add your OPENAI_API_KEY"
    echo ""
    exit 1
fi

# Basic env var reminder
if ! grep -q "OPENAI_API_KEY" .env; then
    echo -e "${YELLOW}⚠️  OPENAI_API_KEY is missing from .env${NC}"
fi
if ! grep -q "TAVILY_API_KEY" .env; then
    echo -e "${YELLOW}⚠️  TAVILY_API_KEY is missing from .env (required for deep research)${NC}"
fi
if ! grep -q "EXA_API_KEY" .env; then
    echo -e "${YELLOW}⚠️  EXA_API_KEY is missing from .env (required for LinkedIn research)${NC}"
fi

# Check if venv exists
if [ ! -d "venv" ]; then
    echo -e "${RED}❌ Virtual environment not found!${NC}"
    echo ""
    echo "Create it with:"
    echo "  python -m venv venv"
    echo "  source venv/bin/activate"
    echo "  pip install -r apps/api/requirements.txt"
    echo ""
    exit 1
fi

# Check if temporal is installed
if ! command -v temporal &> /dev/null; then
    echo -e "${RED}❌ Temporal CLI not found!${NC}"
    echo ""
    echo "Install it with:"
    echo "  brew install temporal"
    echo ""
    exit 1
fi

echo -e "${GREEN}✅ All prerequisites found!${NC}"
echo ""
echo "This script will open multiple terminal windows:"
echo "  1. Temporal Server (http://localhost:8233)"
echo "  2. Temporal Worker (temporal/worker.py)"
echo "  3. FastAPI Server (http://localhost:8000)"
echo "  4. (Optional) Next.js dev server (http://localhost:3000)"
echo ""
echo -e "${YELLOW}Press Enter to continue or Ctrl+C to cancel...${NC}"
read

START_WEB="n"
read -p "Start Next.js dev server as well? (y/N): " START_WEB_INPUT
if [[ "$START_WEB_INPUT" == "y" || "$START_WEB_INPUT" == "Y" ]]; then
    START_WEB="y"
fi

# macOS - use Terminal.app
if [[ "$OSTYPE" == "darwin"* ]]; then
    echo "Opening terminal windows..."
    
    # Terminal 1: Temporal Server
    osascript <<EOF
tell application "Terminal"
    do script "cd '$PROJECT_DIR' && echo '▶️  Starting Temporal Server...' && temporal server start-dev"
    activate
end tell
EOF
    
    sleep 2
    
    # Terminal 2: Worker
    osascript <<EOF
tell application "Terminal"
    do script "cd '$PROJECT_DIR' && source venv/bin/activate && echo '▶️  Starting Temporal Worker...' && python temporal/worker.py"
end tell
EOF
    
    sleep 2
    
    # Terminal 3: API
    osascript <<EOF
tell application "Terminal"
    do script "cd '$API_DIR' && source ../../venv/bin/activate && echo '▶️  Starting FastAPI Server...' && uvicorn main:app --reload --port 8000"
end tell
EOF

    if [[ "$START_WEB" == "y" ]]; then
        sleep 2
        osascript <<EOF
tell application "Terminal"
    do script "cd '$WEB_DIR' && echo '▶️  Starting Next.js Dev Server...' && pnpm install && pnpm dev"
end tell
EOF
    fi
    
    echo ""
    echo -e "${GREEN}✅ Services starting in new terminal windows!${NC}"
    echo ""
    echo "Wait ~10 seconds for everything to start, then:"
    echo ""
    echo "  Run backend tests:"
    echo "    source venv/bin/activate && python -m pytest apps/api/tests/test_deep_research.py"
    echo ""
    echo "  Try the standard agent:"
    echo "    curl -X POST http://localhost:8000/api/research-agent/analyze \\"
    echo "      -H 'Content-Type: application/json' \\"
    echo "      -d '{\"job_title\": \"Software Engineer\"}'"
    echo ""
    echo "  Try the Resume Tailor Pro workflow:"
    echo "    curl -X POST http://localhost:8000/api/research-agent/deep-analyze \\"
    echo "      -H 'Content-Type: application/json' \\"
    echo "      -d '{\"job_url\": \"https://example.com/job\", \"company_name\": \"Acme\", \"job_title\": \"Senior Engineer\", \"linkedin_url\": \"https://linkedin.com/in/yourprofile\"}'"
    echo ""
    echo "  Then poll status:"
    echo "    curl http://localhost:8000/api/research-agent/deep-status/<workflow_id>"
    echo ""
    echo "  View Temporal UI:"
    echo "    open http://localhost:8233"
    echo ""
    echo "  View API docs:"
    echo "    open http://localhost:8000/docs"
    echo ""
    
else
    # Linux/Other - provide tmux instructions
    echo -e "${YELLOW}⚠️  Auto-start is macOS only.${NC}"
    echo ""
    echo "On Linux, use tmux:"
    echo ""
    echo "  # Terminal 1"
    echo "  temporal server start-dev"
    echo ""
    echo "  # Terminal 2"
    echo "  cd '$PROJECT_DIR' && source venv/bin/activate && python temporal/worker.py"
    echo ""
    echo "  # Terminal 3"
    echo "  cd '$API_DIR' && source ../../venv/bin/activate && uvicorn main:app --reload --port 8000"
    echo ""
    echo "  # (Optional) Terminal 4 - Next.js"
    echo "  cd '$WEB_DIR' && pnpm install && pnpm dev"
    echo ""
fi
