"""
Main Window for JARVIS.
Iron Man style interface with reactive orb, sidebar, conversation panel, and task panel.
"""

import asyncio
from datetime import datetime
from typing import Dict, Any, List, Optional

from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QLabel, QPushButton, QTextEdit, QLineEdit, QListWidget,
    QListWidgetItem, QScrollArea, QFrame, QSizePolicy,
    QGraphicsDropShadowEffect, QProgressBar, QMenu
)
from PySide6.QtCore import (
    Qt, QTimer, QPropertyAnimation, QEasingCurve, QRect,
    QPoint, QSize, Signal, Slot, QThread, QObject
)
from PySide6.QtGui import (
    QFont, QColor, QPalette, QPainter, QBrush, QPen,
    QLinearGradient, QRadialGradient, QPixmap, QIcon,
    QTextCursor, QTextCharFormat, QTextBlockFormat
)

from application.config_loader import get_config
from interface.orb_widget import OrbWidget
from interface.sidebar import Sidebar
from interface.conversation_panel import ConversationPanel
from interface.task_panel import TaskPanel
from interface.command_input import CommandInput
from application.logging_setup import get_logger

logger = get_logger(__name__)


class MainWindow(QMainWindow):
    """Main JARVIS window with Iron Man style UI."""

    def __init__(self, config, subsystems: Dict):
        super().__init__()
        self.config = config
        self.subsystems = subsystems
        self.ui_config = config.ui
        self._voice_state = "idle"
        self._setup_ui()
        self._setup_styles()
        self._setup_animations()

    def _setup_ui(self) -> None:
        """Set up the main UI layout."""
        self.setWindowTitle("JARVIS")
        self.setMinimumSize(1400, 900)
        self.resize(1600, 1000)
        
        # Remove window frame for custom styling
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.setAttribute(Qt.WA_TranslucentBackground)
        
        # Central widget with main layout
        central = QWidget()
        central.setObjectName("centralWidget")
        self.setCentralWidget(central)
        
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        # Create main splitter
        self.main_splitter = QSplitter(Qt.Horizontal)
        self.main_splitter.setChildrenCollapsible(False)
        main_layout.addWidget(self.main_splitter)
        
        # Left sidebar
        self.sidebar = Sidebar(self.config, self.subsystems)
        self.sidebar.setFixedWidth(self.ui_config.sidebar_width)
        self.main_splitter.addWidget(self.sidebar)
        
        # Center panel (conversation + orb)
        center_widget = QWidget()
        center_widget.setObjectName("centerPanel")
        center_layout = QVBoxLayout(center_widget)
        center_layout.setContentsMargins(16, 16, 16, 16)
        center_layout.setSpacing(16)
        
        # Orb widget (centerpiece)
        self.orb = OrbWidget(self.config)
        self.orb.setFixedSize(280, 280)
        center_layout.addWidget(self.orb, alignment=Qt.AlignHCenter)
        
        # Status label
        self.status_label = QLabel("JARVIS Ready")
        self.status_label.setObjectName("statusLabel")
        self.status_label.setAlignment(Qt.AlignCenter)
        center_layout.addWidget(self.status_label)
        
        # Conversation panel
        self.conversation = ConversationPanel(self.config)
        center_layout.addWidget(self.conversation, stretch=1)
        
        # Command input at bottom
        self.command_input = CommandInput(self.config)
        self.command_input.command_submitted.connect(self._on_command_submitted)
        center_layout.addWidget(self.command_input)
        
        self.main_splitter.addWidget(center_widget)
        
        # Right task panel
        self.task_panel = TaskPanel(self.config)
        self.task_panel.setFixedWidth(self.ui_config.right_panel_width)
        self.main_splitter.addWidget(self.task_panel)
        
        # Set splitter sizes
        self.main_splitter.setSizes([
            self.ui_config.sidebar_width,
            800,
            self.ui_config.right_panel_width
        ])

    def _setup_styles(self) -> None:
        """Apply Iron Man style theme."""
        accent = self.ui_config.accent_color
        
        # Color palette
        if accent == "cyan":
            primary = "#00D4FF"
            primary_glow = "#00FFFF"
            secondary = "#FF6B00"  # Amber accent
        elif accent == "amber":
            primary = "#FF6B00"
            primary_glow = "#FFB800"
            secondary = "#00D4FF"
        else:
            primary = "#00D4FF"
            primary_glow = "#00FFFF"
            secondary = "#FF6B00"

        # Pre-compute rgba values
        primary_rgba_30 = self._hex_to_rgba(primary, 0.3)
        primary_rgba_50 = self._hex_to_rgba(primary, 0.5)
        primary_rgba_25 = self._hex_to_rgba(primary, 0.25)
        primary_rgba_10 = self._hex_to_rgba(primary, 0.1)
        primary_rgba_20 = self._hex_to_rgba(primary, 0.2)

        self.setStyleSheet(f"""
            #centralWidget {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 #0A0E17, stop:0.5 #0D1117, stop:1 #0A0E17);
                border-radius: {self.ui_config.corner_radius}px;
            }}
            
            #centerPanel {{
                background: rgba(13, 17, 23, 0.8);
                border: 1px solid {primary_rgba_50};
                border-radius: {self.ui_config.corner_radius}px;
            }}
            
            #statusLabel {{
                color: {primary};
                font-size: 14px;
                font-weight: 500;
                letter-spacing: 2px;
                text-transform: uppercase;
            }}
            
            QSplitter::handle {{
                background: {primary_rgba_25};
                width: 1px;
            }}
            
            QSplitter::handle:hover {{
                background: {primary};
            }}
            
            QScrollBar:vertical {{
                background: rgba(0, 0, 0, 0);
                width: 8px;
                margin: 0;
            }}
            
            QScrollBar::handle:vertical {{
                background: {primary_rgba_50};
                border-radius: 4px;
                min-height: 30px;
            }}
            
            QScrollBar::handle:vertical:hover {{
                background: {primary};
            }}
            
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0;
            }}
        """)

    def _hex_to_rgb(self, hex_color: str) -> str:
        """Convert hex to rgb string."""
        hex_color = hex_color.lstrip('#')
        r = int(hex_color[0:2], 16)
        g = int(hex_color[2:4], 16)
        b = int(hex_color[4:6], 16)
        return f"{r}, {g}, {b}"
    
    def _hex_to_rgba(self, hex_color: str, alpha: float) -> str:
        """Convert hex to rgba string with alpha."""
        hex_color = hex_color.lstrip('#')
        r = int(hex_color[0:2], 16)
        g = int(hex_color[2:4], 16)
        b = int(hex_color[4:6], 16)
        return f"rgba({r}, {g}, {b}, {alpha})"

    def _setup_animations(self) -> None:
        """Set up state transition animations."""
        self._state_animations = {}

    @Slot(str)
    def _on_command_submitted(self, command: str) -> None:
        """Handle command from input."""
        # This will be connected to execution engine
        logger.info(f"Command submitted: {command}")
        self.conversation.add_user_message(command)
        self.command_input.clear()
        
        # Trigger execution via subsystem
        execution = self.subsystems.get('execution')
        if execution:
            asyncio.create_task(self._execute_command(command))

    async def _execute_command(self, command: str) -> None:
        """Execute command asynchronously."""
        execution = self.subsystems.get('execution')
        if execution:
            result = await execution.execute(command)
            
            # Add assistant response
            self.conversation.add_assistant_message(result.message)
            
            # Update status
            if result.success:
                self.set_voice_state("idle")
            else:
                self.set_voice_state("error")

    async def initialize(self) -> bool:
        """Initialize window components."""
        self.orb.initialize()
        self.sidebar.initialize()
        self.conversation.initialize()
        self.task_panel.initialize()
        self.command_input.initialize()
        return True

    def set_voice_state(self, state: str) -> None:
        """Update voice state and UI."""
        self._voice_state = state
        
        # Update orb
        self.orb.set_state(state)
        
        # Update status label
        state_labels = {
            "idle": "JARVIS Ready",
            "wake_word_detected": "Wake Word Detected",
            "listening": "Listening...",
            "understanding": "Understanding...",
            "thinking": "Thinking...",
            "executing": "Executing...",
            "speaking": "Speaking...",
            "followup_listening": "Awaiting Follow-up",
            "error": "Error",
            "permission_required": "Permission Required"
        }
        self.status_label.setText(state_labels.get(state, state))
        
        # Update command input
        self.command_input.set_state(state)

    def add_conversation_entry(self, entry: Dict) -> None:
        """Add conversation entry."""
        self.conversation.add_entry(entry)

    def add_task(self, task: Dict) -> None:
        """Add running task."""
        self.task_panel.add_task(task)

    def update_task(self, task_id: str, updates: Dict) -> None:
        """Update task."""
        self.task_panel.update_task(task_id, updates)

    def remove_task(self, task_id: str) -> None:
        """Remove task."""
        self.task_panel.remove_task(task_id)

    def closeEvent(self, event) -> None:
        """Handle close event - minimize to tray instead."""
        event.ignore()
        self.hide()