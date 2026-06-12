#!/usr/bin/env bash
# ApplyForMe — Mac Installer
# Usage: bash install.sh
set -euo pipefail

APP_NAME="ApplyForMe"
INSTALL_DIR="$HOME/$APP_NAME"
VENV_DIR="$INSTALL_DIR/venv"
DESKTOP="$HOME/Desktop"
APP_BUNDLE="$DESKTOP/$APP_NAME.app"

echo ""
echo "╔══════════════════════════════════════════════╗"
echo "║        ApplyForMe — Mac Installer            ║"
echo "╚══════════════════════════════════════════════╝"
echo ""

# ── 1. Check Python 3 ─────────────────────────────────────────────────────────
echo "Checking Python 3..."
if command -v python3 &>/dev/null; then
    PYTHON=$(command -v python3)
    PY_VER=$($PYTHON --version 2>&1)
    echo "  Found: $PY_VER at $PYTHON"
else
    echo ""
    echo "ERROR: python3 not found."
    echo "Install Python 3.10+ from https://www.python.org/downloads/macos/"
    echo "Or install via Homebrew:  brew install python@3.11"
    exit 1
fi

# Require at least Python 3.9
PY_MINOR=$($PYTHON -c "import sys; print(sys.version_info.minor)")
PY_MAJOR=$($PYTHON -c "import sys; print(sys.version_info.major)")
if [ "$PY_MAJOR" -lt 3 ] || { [ "$PY_MAJOR" -eq 3 ] && [ "$PY_MINOR" -lt 9 ]; }; then
    echo "ERROR: Python 3.9 or newer required. Found $($PYTHON --version)"
    exit 1
fi

# ── 2. Copy source to ~/ApplyForMe ────────────────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SOURCE_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"

echo ""
echo "Installing to: $INSTALL_DIR"

if [ -d "$INSTALL_DIR" ]; then
    echo "  Existing installation found — updating..."
    # Preserve user data
    for d in data config/config.yaml resumes; do
        if [ -e "$INSTALL_DIR/$d" ]; then
            TMP_BACKUP="/tmp/applyforme_backup_$$"
            mkdir -p "$TMP_BACKUP"
            cp -r "$INSTALL_DIR/$d" "$TMP_BACKUP/" 2>/dev/null || true
        fi
    done
fi

mkdir -p "$INSTALL_DIR"

# Copy source files (exclude venv, dist, build, .git, data/applications.db, sessions)
rsync -a --exclude='venv/' \
         --exclude='dist/' \
         --exclude='build/' \
         --exclude='.git/' \
         --exclude='__pycache__/' \
         --exclude='*.pyc' \
         --exclude='data/applications.db' \
         --exclude='data/sessions/' \
         --exclude='.DS_Store' \
         "$SOURCE_DIR/" "$INSTALL_DIR/"

echo "  Files copied."

# Restore user data if we backed it up
if [ -d "/tmp/applyforme_backup_$$" ]; then
    cp -r "/tmp/applyforme_backup_$$/"* "$INSTALL_DIR/" 2>/dev/null || true
    rm -rf "/tmp/applyforme_backup_$$"
    echo "  User data preserved."
fi

# Ensure required directories exist
mkdir -p "$INSTALL_DIR/data"
mkdir -p "$INSTALL_DIR/data/sessions"
mkdir -p "$INSTALL_DIR/config"
mkdir -p "$INSTALL_DIR/resumes"
mkdir -p "$INSTALL_DIR/logs"

# ── 3. Create virtual environment ─────────────────────────────────────────────
echo ""
echo "Creating virtual environment..."
if [ ! -d "$VENV_DIR" ]; then
    $PYTHON -m venv "$VENV_DIR"
    echo "  venv created at $VENV_DIR"
else
    echo "  venv already exists — skipping creation"
fi

PIP="$VENV_DIR/bin/pip"
VENV_PYTHON="$VENV_DIR/bin/python"

# Upgrade pip silently
"$PIP" install --upgrade pip --quiet

# ── 4. Install Python dependencies ────────────────────────────────────────────
echo ""
echo "Installing Python dependencies..."
if [ -f "$INSTALL_DIR/requirements.txt" ]; then
    "$PIP" install -r "$INSTALL_DIR/requirements.txt" --quiet
    echo "  Dependencies installed."
else
    echo "  WARNING: requirements.txt not found — installing core deps manually"
    "$PIP" install --quiet \
        flask \
        playwright \
        pyyaml \
        anthropic \
        imaplib2 \
        python-dotenv
fi

# ── 5. Install Playwright browsers ────────────────────────────────────────────
echo ""
echo "Installing Playwright Chromium browser..."
"$VENV_PYTHON" -m playwright install chromium
echo "  Playwright Chromium installed."

# ── 6. Create default config if missing ───────────────────────────────────────
if [ ! -f "$INSTALL_DIR/config/config.yaml" ]; then
    echo ""
    echo "Creating default config file..."
    cat > "$INSTALL_DIR/config/config.yaml" <<'YAML'
personal:
  first_name: ""
  last_name: ""
  email: ""
  phone: ""
  linkedin_url: ""
  github_url: ""
  location:
    city: ""
    state: ""
    zip: ""
    country: USA
  authorized_to_work: true
  require_sponsorship: false

claude_api_key: ""
cover_letter_template: ""

answers:
  years_experience: "8"
  highest_education: "Bachelor's"
  field_of_study: "Computer Science"
  desired_hourly_rate: "85"
  current_employer: "Self-employed"
  start_availability: "Immediately"

criteria:
  min_hourly_rate: 65
  max_hourly_rate: 200
  excluded_keywords:
    - "W2 only"
    - "No C2C"
    - "No corp-to-corp"
    - "Security clearance required"
    - "TS/SCI"

profiles:
  frontend:
    enabled: true
    resume_path: ""
    search_queries:
      - "React developer C2C remote"
      - "Frontend engineer contract"
  backend:
    enabled: true
    resume_path: ""
    search_queries:
      - "Node.js backend developer C2C"
      - "Python backend engineer remote"
  fullstack:
    enabled: true
    resume_path: ""
    search_queries:
      - "Full stack developer C2C"
      - "Full-stack engineer remote contract"

portals:
  dice:
    enabled: true
    username: ""
    password: ""
  indeed:
    enabled: false
    username: ""
    password: ""
  ziprecruiter:
    enabled: false
    username: ""
    password: ""
  glassdoor:
    enabled: false
    username: ""
    password: ""
  techfetch:
    enabled: false
    username: ""
    password: ""
  monster:
    enabled: false
    username: ""
    password: ""
  careerbuilder:
    enabled: false
    username: ""
    password: ""

email:
  gmail_address: ""
  gmail_app_password: ""

settings:
  headless: true
  dry_run: true
  max_jobs_per_run: 100
  max_jobs_per_portal: 30
  delay_min_seconds: 3
  delay_max_seconds: 8
  skip_already_applied: true
  log_level: INFO
YAML
    echo "  Default config created — open the dashboard to configure."
fi

# ── 7. Create launcher script ──────────────────────────────────────────────────
LAUNCHER="$INSTALL_DIR/launch_dashboard.sh"
cat > "$LAUNCHER" <<LAUNCHER
#!/usr/bin/env bash
# ApplyForMe Dashboard Launcher
cd "$INSTALL_DIR"
source "$VENV_DIR/bin/activate"

# Open browser after a short delay
(sleep 2 && open "http://localhost:5000") &

echo ""
echo "Starting ApplyForMe dashboard at http://localhost:5000"
echo "Press Ctrl+C to stop."
echo ""

export FLASK_APP="src/web/app.py"
python -c "from src.web.app import create_app; app = create_app(); app.run(host='0.0.0.0', port=5000, debug=False)"
LAUNCHER
chmod +x "$LAUNCHER"

# ── 8. Create .app bundle on Desktop ─────────────────────────────────────────
echo ""
echo "Creating $APP_NAME.app on Desktop..."

# Remove old bundle if it exists
[ -d "$APP_BUNDLE" ] && rm -rf "$APP_BUNDLE"

# Create bundle structure
mkdir -p "$APP_BUNDLE/Contents/MacOS"
mkdir -p "$APP_BUNDLE/Contents/Resources"

# Info.plist
cat > "$APP_BUNDLE/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleExecutable</key>
    <string>ApplyForMe</string>
    <key>CFBundleIdentifier</key>
    <string>com.applyforme.dashboard</string>
    <key>CFBundleName</key>
    <string>ApplyForMe</string>
    <key>CFBundleDisplayName</key>
    <string>ApplyForMe</string>
    <key>CFBundleVersion</key>
    <string>1.0</string>
    <key>CFBundleShortVersionString</key>
    <string>1.0</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>CFBundleSignature</key>
    <string>????</string>
    <key>LSMinimumSystemVersion</key>
    <string>10.15</string>
    <key>NSHighResolutionCapable</key>
    <true/>
    <key>LSUIElement</key>
    <false/>
</dict>
</plist>
PLIST

# Main executable inside .app bundle
cat > "$APP_BUNDLE/Contents/MacOS/ApplyForMe" <<APPSCRIPT
#!/usr/bin/env bash
# ApplyForMe.app launcher
INSTALL_DIR="$INSTALL_DIR"
VENV_DIR="$VENV_DIR"

# Check installation
if [ ! -d "\$INSTALL_DIR" ]; then
    osascript -e 'display alert "ApplyForMe not found" message "Please run install.sh again from the ApplyForMe folder." as critical'
    exit 1
fi

cd "\$INSTALL_DIR"
source "\$VENV_DIR/bin/activate"

# Check if already running
if curl -s http://localhost:5000/api/run/status &>/dev/null; then
    open "http://localhost:5000"
    exit 0
fi

# Start dashboard in background
export FLASK_APP="src/web/app.py"
nohup python -c "from src.web.app import create_app; app = create_app(); app.run(host='0.0.0.0', port=5000, debug=False)" \
    >> "\$INSTALL_DIR/logs/dashboard.log" 2>&1 &

echo \$! > "\$INSTALL_DIR/data/.dashboard.pid"

# Wait for server to start (up to 10 seconds)
for i in \$(seq 1 20); do
    if curl -s http://localhost:5000/ &>/dev/null; then
        break
    fi
    sleep 0.5
done

open "http://localhost:5000"
APPSCRIPT
chmod +x "$APP_BUNDLE/Contents/MacOS/ApplyForMe"

echo "  ApplyForMe.app created on Desktop."

# ── 9. Summary ────────────────────────────────────────────────────────────────
echo ""
echo "╔══════════════════════════════════════════════════════════════╗"
echo "║                  Installation Complete!                     ║"
echo "╠══════════════════════════════════════════════════════════════╣"
echo "║  Installed to:  $INSTALL_DIR"
echo "║  Desktop app:   ApplyForMe.app (double-click to open)"
echo "║  Or run:        bash ~/ApplyForMe/launch_dashboard.sh"
echo "╠══════════════════════════════════════════════════════════════╣"
echo "║  NEXT STEPS:                                                 ║"
echo "║  1. Double-click ApplyForMe.app on your Desktop             ║"
echo "║  2. Go to Config and fill in your personal info             ║"
echo "║  3. Add resume paths for each profile                       ║"
echo "║  4. Enable Dice portal and enter credentials                ║"
echo "║  5. Go to Run Bot → enable Dry Run → click Start            ║"
echo "╚══════════════════════════════════════════════════════════════╝"
echo ""

# Offer to open dashboard now
read -r -p "Open dashboard now? [Y/n] " REPLY
if [[ "${REPLY:-Y}" =~ ^[Yy]$ ]]; then
    bash "$LAUNCHER"
fi
