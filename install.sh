#!/bin/bash
# JARVIS Installation Script for macOS (Apple Silicon)

set -e

echo "╔══════════════════════════════════════════════════════════════╗"
echo "║          JARVIS - Personal AI Desktop Assistant              ║"
echo "║              Installation Script for macOS                    ║"
echo "╚══════════════════════════════════════════════════════════════╝"
echo

# Check macOS version
macos_version=$(sw_vers -productVersion)
echo "macOS Version: $macos_version"

# Check architecture
arch=$(uname -m)
echo "Architecture: $arch"

if [[ "$arch" != "arm64" ]]; then
    echo "⚠️  Warning: JARVIS is optimized for Apple Silicon (arm64)"
    echo "   It may work on Intel but performance will be reduced"
fi

# Check Python version
python_version=$(python3 --version 2>&1 | cut -d' ' -f2)
echo "Python Version: $python_version"

# Check if we're in the right directory
if [[ ! -f "run_jarvis.py" ]]; then
    echo "❌ Error: run_jarvis.py not found. Run this script from the JARVIS project root."
    exit 1
fi

echo
echo "📦 Installing system dependencies..."

# Install Homebrew if not present
if ! command -v brew &> /dev/null; then
    echo "Installing Homebrew..."
    /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
    
    # Add to PATH for Apple Silicon
    if [[ "$arch" == "arm64" ]]; then
        eval "$(/opt/homebrew/bin/brew shellenv)"
    fi
fi

# Install system dependencies
echo "Installing system packages via Homebrew..."
brew install \
    portaudio \
    ffmpeg \
    python@3.12 \
    cmake \
    pkg-config

# Install brightness control for screen brightness
if ! command -v brightness &> /dev/null; then
    echo "Installing brightness control..."
    brew install brightness
fi

# Create virtual environment
echo
echo "🐍 Creating Python virtual environment..."
if [[ ! -d "venv" ]]; then
    python3 -m venv venv
fi

# Activate and upgrade pip
source venv/bin/activate
pip install --upgrade pip setuptools wheel

# Install PyTorch with MPS support for Apple Silicon
echo
echo "🔥 Installing PyTorch with MPS support..."
pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu

# Install Python dependencies
echo
echo "📚 Installing Python dependencies..."
pip install -r requirements.txt

# Download Whisper model
echo
echo "🎤 Downloading Whisper model (base)..."
python3 -c "
from faster_whisper import WhisperModel
print('Loading model to cache...')
model = WhisperModel('base', device='cpu', compute_type='int8')
print('✓ Whisper model cached')
"

# Check for Kokoro TTS
echo
echo "🔊 Checking Kokoro TTS..."
python3 -c "
try:
    from kokoro import KPipeline
    print('✓ Kokoro TTS available')
except ImportError:
    print('⚠️  Kokoro TTS not installed, will use macOS say command as fallback')
"

# Create config directory
echo
echo "⚙️  Setting up configuration..."
CONFIG_DIR="$HOME/Library/Application Support/JARVIS"
mkdir -p "$CONFIG_DIR"
mkdir -p "$HOME/Library/Logs/JARVIS"

# Copy default config if not exists
if [[ ! -f "$CONFIG_DIR/config.yaml" ]]; then
    cp config/default.yaml "$CONFIG_DIR/config.yaml"
    echo "✓ Config copied to $CONFIG_DIR/config.yaml"
else
    echo "✓ Config already exists"
fi

# Check Brave Browser
echo
echo "🌐 Checking Brave Browser..."
BRAVE_PATHS=(
    "/Applications/Brave Browser.app"
    "/Applications/Brave Browser Beta.app"
    "/Applications/Brave Browser Nightly.app"
)

BRAVE_FOUND=false
for path in "${BRAVE_PATHS[@]}"; do
    if [[ -d "$path" ]]; then
        echo "✓ Found Brave at: $path"
        BRAVE_FOUND=true
        break
    fi
done

if [[ "$BRAVE_FOUND" = false ]]; then
    echo "⚠️  Brave Browser not found. Please install from https://brave.com/"
    echo "   JARVIS will work but browser automation requires Brave."
fi

# Check Ollama for local LLM
echo
echo "🤖 Checking Ollama (for local LLM)..."
if command -v ollama &> /dev/null; then
    echo "✓ Ollama found: $(ollama --version)"
    echo "   Pulling default model (llama3.2:3b)..."
    ollama pull llama3.2:3b &
else
    echo "⚠️  Ollama not found. Install from https://ollama.ai/"
    echo "   JARVIS can use OpenAI/Anthropic APIs as alternatives."
fi

# Permissions guidance
echo
echo "🔐 macOS Permissions Required:"
echo "   JARVIS needs these permissions (grant on first run):"
echo "   • Microphone - for voice commands"
echo "   • Accessibility - for app/window control"
echo "   • Screen Recording - for browser automation"
echo "   • Automation - for Apple Events"
echo
echo "   To grant: System Settings > Privacy & Security > [Permission]"
echo "   Enable for: Terminal (or your Python app)"

# Create launch script
echo
echo "🚀 Creating launch script..."
cat > launch_jarvis.sh << 'EOF'
#!/bin/bash
# JARVIS Launch Script

cd "$(dirname "$0")"
source venv/bin/activate

# Set environment for Apple Silicon
export PYTORCH_ENABLE_MPS_FALLBACK=1
export TOKENIZERS_PARALLELISM=false

# Run JARVIS
python3 run_jarvis.py "$@"
EOF
chmod +x launch_jarvis.sh

echo
echo "╔══════════════════════════════════════════════════════════════╗"
echo "║                    ✅ Installation Complete!                  ║"
echo "╚══════════════════════════════════════════════════════════════╝"
echo
echo "To run JARVIS:"
echo "  ./launch_jarvis.sh"
echo
echo "Or with options:"
echo "  ./launch_jarvis.sh --help"
echo "  ./launch_jarvis.sh --test-audio"
echo "  ./launch_jarvis.sh --check-permissions"
echo
echo "Configuration file: $CONFIG_DIR/config.yaml"
echo "Logs: $HOME/Library/Logs/JARVIS/"
echo
echo "First run will prompt for macOS permissions - please grant them!"
echo "Say \"Hey Jarvis\" to activate voice control."