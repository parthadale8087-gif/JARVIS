"""
UI Manager for JARVIS.
Iron Man style desktop interface with reactive orb, sidebar, and panels.
"""

import asyncio
import sys
from pathlib import Path
from typing import Dict, Any, Optional, List
from enum import Enum

from application.config_loader import get_config
from application.logging_setup import get_logger

logger = get_logger(__name__)


class VoiceState(Enum):
    IDLE = "idle"
    WAKE_WORD_DETECTED = "wake_word_detected"
    LISTENING = "listening"
    UNDERSTANDING = "understanding"
    THINKING = "thinking"
    EXECUTING = "executing"
    SPEAKING = "speaking"
    FOLLOWUP_LISTENING = "followup_listening"
    ERROR = "error"
    PERMISSION_REQUIRED = "permission_required"


class UIManager:
    """Manages the JARVIS desktop UI."""

    def __init__(self, config=None, subsystems: Dict = None):
        self.config = config or get_config()
        self.subsystems = subsystems or {}
        self.ui_config = self.config.ui
        self._app = None
        self._window = None
        self._initialized = False
        self._current_state = VoiceState.IDLE
        self._conversation_history: List[Dict] = []
        self._running_tasks: List[Dict] = []

    async def initialize(self) -> bool:
        """Initialize UI subsystem."""
        try:
            # Import Qt here to allow headless operation
            from PySide6.QtWidgets import QApplication
            from PySide6.QtCore import Qt, QTimer
            from PySide6.QtGui import QIcon, QFont
            
            # Create application
            if QApplication.instance() is None:
                self._app = QApplication(sys.argv)
                self._app.setApplicationName("JARVIS")
                self._app.setOrganizationName("JARVIS")
                self._app.setQuitOnLastWindowClosed(False)
            else:
                self._app = QApplication.instance()

            # Set application font
            font = QFont(self.ui_config.font_family, self.ui_config.font_size)
            self._app.setFont(font)

            # Create main window
            from interface.main_window import MainWindow
            self._window = MainWindow(self.config, self.subsystems)
            await self._window.initialize()
            
            self._initialized = True
            logger.info("UI manager initialized")
            return True
        except ImportError:
            logger.warning("PySide6 not available, running headless")
            return True
        except Exception as e:
            logger.exception(f"UI initialization failed: {e}")
            return False

    def run(self) -> int:
        """Run the UI event loop."""
        if self._window:
            self._window.show()
        if self._app:
            return self._app.exec()
        return 0

    def set_state(self, state: VoiceState) -> None:
        """Update voice state."""
        self._current_state = state
        if self._window:
            self._window.set_voice_state(state)

    def add_conversation(self, user_text: str, assistant_text: str, intent: str = "") -> None:
        """Add conversation entry."""
        entry = {
            'user': user_text,
            'assistant': assistant_text,
            'intent': intent,
            'timestamp': asyncio.get_event_loop().time()
        }
        self._conversation_history.append(entry)
        if self._window:
            self._window.add_conversation_entry(entry)

    def add_task(self, task: Dict) -> None:
        """Add running task."""
        self._running_tasks.append(task)
        if self._window:
            self._window.add_task(task)

    def update_task(self, task_id: str, updates: Dict) -> None:
        """Update running task."""
        for task in self._running_tasks:
            if task.get('id') == task_id:
                task.update(updates)
                break
        if self._window:
            self._window.update_task(task_id, updates)

    def remove_task(self, task_id: str) -> None:
        """Remove completed task."""
        self._running_tasks = [t for t in self._running_tasks if t.get('id') != task_id]
        if self._window:
            self._window.remove_task(task_id)

    def get_conversation_history(self) -> List[Dict]:
        return self._conversation_history

    def get_running_tasks(self) -> List[Dict]:
        return self._running_tasks

    async def shutdown(self) -> None:
        """Shutdown UI."""
        if self._window:
            self._window.close()
        if self._app:
            self._app.quit()
        self._initialized = False
        logger.info("UI manager shutdown")