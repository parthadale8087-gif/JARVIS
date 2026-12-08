# JARVIS — Personal AI Desktop Assistant for macOS

> "JARVIS, sometimes you gotta run before you can walk." — Tony Stark

A fully-featured, Iron Man inspired personal AI assistant for macOS with voice control, browser automation, system control, and intelligent task execution.

![JARVIS](https://img.shields.io/badge/macOS-26.6%2B-blue)
![Python](https://img.shields.io/badge/Python-3.12%2B-green)
![Architecture](https://img.shields.io/badge/Arch-Apple%20Silicon-orange)
![License](https://img.shields.io/badge/License-MIT-yellow)

## ✨ Features

### 🎙️ Natural Voice Conversation
- **Custom wake word**: "Hey Jarvis" / "Hello Jarvis"
- **Continuous conversation**: No need to repeat wake phrase (15s follow-up window)
- **Local speech recognition**: Whisper (faster-whisper) for privacy
- **High-quality TTS**: Kokoro neural TTS with multiple voices
- **Noise-aware**: VAD, echo cancellation, adaptive silence detection

### 🖥️ Complete macOS Control
- Open/close/switch applications
- Window management (minimize, maximize, close)
- Finder navigation and file operations
- System volume/brightness control
- Screenshots, screen lock, sleep
- Keyboard/mouse automation via Accessibility

### 🌐 Advanced Browser Intelligence (Brave)
- CDP-based automation (no Selenium needed)
- Search, navigate, click, fill forms
- Multi-tab management
- Content extraction and summarization
- Uses your existing Brave profile (manual sign-in)

### 🎵 Intelligent Music & Video
- **YouTube Music** for songs, **YouTube** for videos
- Fuzzy matching with spelling correction
- Ambiguous result handling with numbered choices
- Playback verification (not just "page opened")
- Context-aware: "Play Pink Lips" → Music, "Play MrBeast" → Video

### 🧠 Layered Intelligence
1. **Direct commands** — Local, instant (open app, set volume)
2. **Intent recognition** — Pattern matching + fuzzy matching
3. **LLM reasoning** — Ollama/OpenAI/Anthropic for complex tasks
4. **Task planning** — Multi-step decomposition and execution
5. **Natural conversation** — Context-aware responses

### 💾 Personal Memory
- SQLite database with WAL mode
- Conversation history
- Long-term memories (preferences, facts)
- User-defined shortcuts
- Export/import/inspect/delete controls

### 🎨 Iron Man Style UI
- Dark graphite/midnight theme
- Electric cyan & warm amber accents
- **Reactive glowing orb** centerpiece
- Glassmorphism panels with subtle animations
- Three-panel layout: Sidebar | Conversation+Orb | Tasks
- Real-time voice state visualization

### 🔒 Security & Privacy
- macOS Keychain for credentials
- Local-first: no data leaves your Mac without consent
- Explicit permission checks with guidance
- No hidden browser authentication
- Action confirmation for destructive operations

## 🚀 Quick Start

### Prerequisites
- macOS 14+ (Sonoma) or later
- Apple Silicon Mac (M1/M2/M3/M4) — Intel supported but slower
- Python 3.12+
- Brave Browser installed

### Installation

```bash
# Clone or navigate to project
cd JARVIS

# Run installer (installs deps, sets up venv, downloads models)
chmod +x install.sh
./install.sh
```

### Running JARVIS

```bash
# Standard launch
./launch_jarvis.sh

# With options
./launch_jarvis.sh --help
./launch_jarvis.sh --test-audio        # Test microphone/speakers
./launch_jarvis.sh --check-permissions # Verify macOS permissions
./launch_jarvis.sh --headless          # Run without UI
```

### First Run
1. **Grant permissions** when macOS prompts (Microphone, Accessibility, Screen Recording, Automation)
2. **Say "Hey Jarvis"** — the orb will pulse and respond "Yes?"
3. **Speak naturally** — "Open Brave and search for AI news"

## 🎮 Example Commands

### Applications
```
"Open Brave"
"Switch to Terminal"
"Close Spotify"
"What apps are running?"
```

### Browser
```
"Open github.com"
"Search for Python async tutorial"
"New tab"
"Close this tab"
"Switch to tab 2"
"What's on this page?"
```

### Music & Video
```
"Play Bohemian Rhapsody"
"Play some jazz music"
"Play the latest MrBeast video"
"Pause" / "Resume"
"Next track"
"Set volume to 40"
"What's playing?"
```

### Files
```
"Find PDF files in Documents"
"Open my Downloads folder"
"Create a folder called Projects on Desktop"
"Read the file notes.txt"
"Organize my Desktop by type"
```

### System
```
"Set volume to 30"
"Lock screen"
"Take a screenshot"
"Type 'Hello world'"
```

### Memory
```
"Remember that I prefer dark mode"
"What did I tell you about my browser?"
"Show my memory"
```

## ⚙️ Configuration

Edit `~/Library/Application Support/JARVIS/config.yaml`:

```yaml
assistant:
  wake_phrases: ["hey jarvis", "hello jarvis"]
  followup_timeout: 15

audio:
  sample_rate: 16000
  vad_threshold: 0.5
  wake_word_sensitivity: 0.7

speech_recognition:
  engine: "whisper"
  model_size: "base"  # tiny, base, small, medium, large

speech_synthesis:
  engine: "kokoro"
  voice: "af_heart"  # af_heart, af_bella, am_michael, etc.

llm:
  provider: "ollama"  # ollama, openai, anthropic
  model: "llama3.2:3b"
  temperature: 0.3

browser:
  default: "brave"

ui:
  theme: "ironman"
  accent_color: "cyan"  # cyan, amber, green, blue
```

### Environment Variables
```bash
export JARVIS_LLM_PROVIDER=openai
export JARVIS_LLM_MODEL=gpt-4
export JARVIS_LLM_BASE_URL=https://api.openai.com/v1
export JARVIS_LOG_LEVEL=DEBUG
```

## 🏗️ Architecture

```
JARVIS/
├── application/          # Core app, config, logging
├── interface/            # PySide6 UI (Iron Man style)
│   ├── main_window.py
│   ├── orb_widget.py     # Reactive glowing orb
│   ├── sidebar.py
│   ├── conversation_panel.py
│   ├── task_panel.py
│   └── command_input.py
├── voice/                # Voice pipeline
│   ├── voice_manager.py
│   └── vad.py
├── wake_word/            # Wake word detection
│   └── wake_detector.py  # Porcupine / openWakeWord / fallback
├── speech_recognition/   # STT
│   └── speech_recognizer.py  # faster-whisper
├── speech_synthesis/     # TTS
│   └── speech_synthesizer.py # Kokoro / macOS say / pyttsx3
├── intelligence/         # LLM
│   └── llm_manager.py    # Ollama / OpenAI / Anthropic
├── intent_engine/        # NLU
│   └── intent_recognizer.py
├── planner/              # Task planning
│   └── task_planner.py
├── execution/            # Execution engine
│   └── execution_engine.py
├── mac_control/          # macOS automation
│   └── mac_controller.py # AppleScript + Accessibility
├── browser_control/      # Brave CDP
│   └── browser_controller.py
├── music_control/        # Music/Video
│   └── music_controller.py
├── file_manager/         # File ops
│   └── file_manager.py
├── memory/               # Persistent memory
│   └── memory_manager.py # SQLite
├── security/             # Permissions, Keychain
│   └── permissions.py
├── settings/             # Runtime settings
│   └── settings_manager.py
└── config/               # Configuration
    └── default.yaml
```

## 🧪 Testing

```bash
# Run unit tests
python -m pytest tests/ -v

# Test specific components
python -m pytest tests/test_intent_recognizer.py -v
python -m pytest tests/test_music_controller.py -v

# Integration test (requires running app)
python -m pytest tests/integration/ -v
```

### Test Categories
| Test | Status |
|------|--------|
| Intent recognition | ✅ Unit tested |
| Command execution | ✅ Unit tested |
| Multi-step workflows | ✅ Unit tested |
| Music vs video routing | ✅ Unit tested |
| Song matching | ✅ Unit tested |
| Browser targeting | 🔄 Integration |
| File operations | ✅ Unit tested |
| Memory persistence | ✅ Unit tested |
| Wake word loading | 🔄 Integration |
| VAD accuracy | 🔄 Integration |
| Speech transcription | 🔄 Integration |
| Mic shutdown during TTS | ✅ Unit tested |
| Follow-up conversation | ✅ Unit tested |
| Error handling | ✅ Unit tested |

## 📦 Dependencies

### Core
- **PySide6** — Native macOS UI
- **PyYAML** — Configuration
- **psutil** — System monitoring

### Audio
- **sounddevice** — Low-latency audio I/O
- **numpy** — Audio processing

### Speech
- **faster-whisper** — Local STT (CTranslate2)
- **torch/torchaudio** — ML backend (MPS on Apple Silicon)
- **kokoro** — Local neural TTS
- **SpeechRecognition** — Fallback STT

### AI
- **ollama** — Local LLM
- **openai/anthropic** — Cloud LLM options

### Browser
- **aiohttp/websocket-client** — CDP communication

## 🛠️ Development

### Adding New Intents
1. Add patterns to `intent_engine/intent_recognizer.py`
2. Map to action in `execution/execution_engine.py`
3. Implement subsystem method

### Adding New Voice Commands
```python
# In intent_recognizer.py _build_patterns()
patterns[IntentType.NEW_INTENT] = [
    (re.compile(r'your regex', re.I), {'param': 1})
]
```

### Custom Wake Words
1. Generate `.ppn` files at [Picovoice Console](https://console.picovoice.ai/)
2. Place in `wake_word/keywords/`
3. Restart JARVIS

## 🐛 Troubleshooting

### "Microphone not working"
```bash
./launch_jarvis.sh --test-audio
# Check System Settings > Privacy > Microphone
```

### "Wake word not detected"
- Lower `wake_word_sensitivity` in config
- Check microphone level in test
- Try "Hey Jarvis" clearly, not too close/far

### "Brave not connecting"
- Ensure Brave is closed before starting JARVIS
- Check port 9222 not in use: `lsof -i :9222`
- Verify Brave path in config

### "Ollama model not found"
```bash
ollama pull llama3.2:3b
# Or change model in config
```

### "Permission denied" errors
```bash
./launch_jarvis.sh --check-permissions
# Grant all in System Settings > Privacy & Security
```

## 📄 License

MIT License — See [LICENSE](LICENSE) for details.

## 🙏 Acknowledgments

- **faster-whisper** by SYSTRAN — Incredible local STT
- **Kokoro** by hexgrad — Beautiful local TTS
- **Ollama** — Local LLM made simple
- **openWakeWord** — Open source wake word
- **PySide6** — Qt for Python
- **Apple** — Metal Performance Shaders for MPS acceleration

## 🤝 Contributing

1. Fork the repository
2. Create feature branch (`git checkout -b feature/amazing`)
3. Commit changes (`git commit -m 'Add amazing feature'`)
4. Push to branch (`git push origin feature/amazing`)
5. Open Pull Request

---

**Built with ❤️ for macOS | Optimized for Apple Silicon**

*"Sir, I've taken the liberty of preparing your morning briefing."*