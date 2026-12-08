#!/bin/bash
# JARVIS Launch Script

cd "$(dirname "$0")"
source venv/bin/activate

# Set environment for Apple Silicon
export PYTORCH_ENABLE_MPS_FALLBACK=1
export TOKENIZERS_PARALLELISM=false

# Run JARVIS
python3 run_jarvis.py "$@"