#!/bin/bash
# One-time setup for the Job Application Bot

set -e
echo "=== Job Application Bot — Setup ==="

# Check Python
if ! command -v python3 &>/dev/null; then
    echo "ERROR: Python 3 is required. Install it from https://python.org"
    exit 1
fi

PYTHON_VERSION=$(python3 -c 'import sys; print(sys.version_info.minor)')
if [ "$PYTHON_VERSION" -lt 10 ]; then
    echo "ERROR: Python 3.10+ required (you have 3.$PYTHON_VERSION)"
    exit 1
fi

# Create virtual environment
if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
fi

source venv/bin/activate

# Install dependencies
echo "Installing Python dependencies..."
pip install --upgrade pip -q
pip install -r requirements.txt -q

# Install Playwright browsers
echo "Installing Playwright browsers (Chromium)..."
playwright install chromium
playwright install-deps chromium 2>/dev/null || true

# Create directories
mkdir -p logs screenshots data resumes

echo ""
echo "=== Setup Complete ==="
echo ""
echo "NEXT STEPS:"
echo "  1. Fill in config/config.yaml with your personal details"
echo "  2. Drop your resumes into the resumes/ folder:"
echo "       resumes/frontend_resume.pdf"
echo "       resumes/backend_resume.pdf"
echo "       resumes/fullstack_resume.pdf"
echo "  3. Activate the venv: source venv/bin/activate"
echo "  4. Do a dry run first to verify filters: python main.py --dry-run"
echo "  5. Run for real: python main.py"
echo ""
echo "Useful commands:"
echo "  python main.py --stats              # See what's been applied to"
echo "  python main.py --portal dice        # Run only Dice"
echo "  python main.py --profile frontend   # Run only frontend profile"
