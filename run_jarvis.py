#!/usr/bin/env python3
"""
JARVIS - Personal AI Desktop Assistant for macOS
Main entry point.
"""

import sys
import os
import asyncio
import argparse
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from application.main import main
from application.config_loader import ConfigLoader
from application.logging_setup import setup_logging


def parse_args():
    parser = argparse.ArgumentParser(description="JARVIS - Personal AI Desktop Assistant")
    parser.add_argument(
        '--config', '-c',
        type=str,
        help='Path to config file'
    )
    parser.add_argument(
        '--headless',
        action='store_true',
        help='Run without UI (headless mode)'
    )
    parser.add_argument(
        '--log-level',
        choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
        default='INFO',
        help='Set log level'
    )
    parser.add_argument(
        '--test-audio',
        action='store_true',
        help='Test audio devices and exit'
    )
    parser.add_argument(
        '--check-permissions',
        action='store_true',
        help='Check macOS permissions and exit'
    )
    return parser.parse_args()


async def test_audio():
    """Test audio input/output devices."""
    import sounddevice as sd
    
    print("Available audio devices:")
    print("-" * 60)
    devices = sd.query_devices()
    for i, dev in enumerate(devices):
        in_out = ""
        if dev['max_input_channels'] > 0:
            in_out += " IN"
        if dev['max_output_channels'] > 0:
            in_out += " OUT"
        default = " (DEFAULT)" if i == sd.default.device[0] or i == sd.default.device[1] else ""
        print(f"  [{i}] {dev['name']}{in_out}{default}")
    
    print("\nDefault input:", sd.default.device[0])
    print("Default output:", sd.default.device[1])
    
    # Test recording
    print("\nTesting microphone (2 seconds)...")
    try:
        recording = sd.rec(int(2 * 16000), samplerate=16000, channels=1, dtype='float32')
        sd.wait()
        level = abs(recording).mean()
        print(f"Audio level: {level:.4f} {'✓ OK' if level > 0.001 else '✗ Too quiet'}")
    except Exception as e:
        print(f"Recording test failed: {e}")
    
    # Test playback
    print("Testing speaker (beep)...")
    try:
        import numpy as np
        t = np.linspace(0, 0.5, int(0.5 * 16000))
        beep = 0.3 * np.sin(2 * np.pi * 440 * t).astype(np.float32)
        sd.play(beep, 16000)
        sd.wait()
        print("Playback test: ✓ OK")
    except Exception as e:
        print(f"Playback test failed: {e}")


async def check_permissions():
    """Check macOS permissions."""
    from security.permissions import PermissionManager
    from application.config_loader import get_config
    
    config = get_config()
    pm = PermissionManager(config)
    results = await pm.check_all()
    
    print("macOS Permissions Status:")
    print("-" * 60)
    for perm, granted in results.items():
        status = "✓ GRANTED" if granted else "✗ DENIED"
        print(f"  {perm:20s}: {status}")
    
    print("\nTo grant permissions:")
    print("  System Settings > Privacy & Security > [Permission] > Enable for Terminal/Python")


def setup_environment():
    """Set up environment variables for macOS."""
    # Enable Metal Performance Shaders for PyTorch on Apple Silicon
    os.environ['PYTORCH_ENABLE_MPS_FALLBACK'] = '1'
    
    # Set matplotlib backend if needed
    os.environ['MPLBACKEND'] = 'Agg'
    
    # Disable tokenizer parallelism warning
    os.environ['TOKENIZERS_PARALLELISM'] = 'false'


if __name__ == '__main__':
    args = parse_args()
    setup_environment()
    
    # Load config early
    if args.config:
        config_loader = ConfigLoader()
        config_loader.load(args.config)
    
    # Handle special commands
    if args.test_audio:
        asyncio.run(test_audio())
        sys.exit(0)
    
    if args.check_permissions:
        asyncio.run(check_permissions())
        sys.exit(0)
    
    # Run main application
    try:
        exit_code = main()
        sys.exit(exit_code)
    except KeyboardInterrupt:
        print("\nJARVIS stopped by user")
        sys.exit(130)
    except Exception as e:
        print(f"Fatal error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)