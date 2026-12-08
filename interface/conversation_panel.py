"""
Conversation Panel for JARVIS.
Displays conversation history with user/assistant messages.
"""

from datetime import datetime
from typing import Dict, Any, List

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QScrollArea, QFrame, QLabel,
    QSizePolicy
)
from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QFont, QColor, QTextCharFormat, QTextCursor

from application.config_loader import get_config
from application.logging_setup import get_logger

logger = get_logger(__name__)


class MessageBubble(QFrame):
    """Individual message bubble."""

    def __init__(self, text: str, is_user: bool, timestamp: str = "", intent: str = ""):
        super().__init__()
        self.setObjectName("userBubble" if is_user else "assistantBubble")
        self.setFrameShape(QFrame.NoFrame)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(4)
        
        # Header with role and time
        header_layout = QVBoxLayout()
        header_layout.setSpacing(2)
        
        role_label = QLabel("You" if is_user else "JARVIS")
        role_label.setObjectName("messageRole")
        role_label.setFont(QFont("SF Pro Display", 10, QFont.Medium))
        header_layout.addWidget(role_label)
        
        if intent and not is_user:
            intent_label = QLabel(f"Intent: {intent}")
            intent_label.setObjectName("messageIntent")
            intent_label.setFont(QFont("SF Pro Display", 9))
            header_layout.addWidget(intent_label)
        
        time_label = QLabel(timestamp)
        time_label.setObjectName("messageTime")
        time_label.setFont(QFont("SF Pro Display", 8))
        header_layout.addWidget(time_label)
        
        layout.addLayout(header_layout)
        
        # Message text
        self.text_label = QLabel(text)
        self.text_label.setObjectName("messageText")
        self.text_label.setWordWrap(True)
        self.text_label.setFont(QFont("SF Pro Display", 13))
        self.text_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.text_label)
        
        # Size policy
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)


class ConversationPanel(QWidget):
    """Panel displaying conversation history."""

    def __init__(self, config):
        super().__init__()
        self.config = config
        self.ui_config = config.ui
        self._messages: List[Dict] = []
        self._setup_ui()

    def _setup_ui(self) -> None:
        """Set up conversation panel UI."""
        self.setObjectName("conversationPanel")
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        # Header
        header = QLabel("Conversation")
        header.setObjectName("panelHeader")
        header.setFont(QFont(self.ui_config.font_family, 14, QFont.Bold))
        layout.addWidget(header)
        
        # Scroll area for messages
        self.scroll_area = QScrollArea()
        self.scroll_area.setObjectName("conversationScroll")
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.scroll_area.setFrameShape(QFrame.NoFrame)
        
        # Container for messages
        self.messages_container = QWidget()
        self.messages_container.setObjectName("messagesContainer")
        self.messages_layout = QVBoxLayout(self.messages_container)
        self.messages_layout.setContentsMargins(16, 16, 16, 16)
        self.messages_layout.setSpacing(12)
        self.messages_layout.addStretch()
        
        self.scroll_area.setWidget(self.messages_container)
        layout.addWidget(self.scroll_area, stretch=1)
        
        self._apply_styles()

    def _apply_styles(self) -> None:
        """Apply conversation panel styles."""
        accent = self.ui_config.accent_color
        if accent == "cyan":
            primary = "#00D4FF"
            user_bg = "#00D4FF30"
            user_border = "#00D4FF60"
            assistant_bg = "#1A1F2E"
            assistant_border = "#2A3F4A"
        elif accent == "amber":
            primary = "#FF6B00"
            user_bg = "#FF6B0030"
            user_border = "#FF6B0060"
            assistant_bg = "#1A1F2E"
            assistant_border = "#3A2A1A"
        else:
            primary = "#00D4FF"
            user_bg = "#00D4FF30"
            user_border = "#00D4FF60"
            assistant_bg = "#1A1F2E"
            assistant_border = "#2A3F4A"

        primary_rgba_30 = self._hex_to_rgba(primary, 0.3)

        self.setStyleSheet(f"""
            #conversationPanel {{
                background: rgba(13, 17, 23, 0.6);
                border: 1px solid {primary_rgba_30};
                border-radius: 12px;
            }}
            
            #panelHeader {{
                color: {primary};
                padding: 16px;
                border-bottom: 1px solid {primary_rgba_30};
            }}
            
            #conversationScroll {{
                background: transparent;
                border: none;
            }}
            
            #messagesContainer {{
                background: transparent;
            }}
            
            #userBubble {{
                background: {user_bg};
                border: 1px solid {user_border};
                border-radius: 16px;
                border-bottom-right-radius: 4px;
            }}
            
            #assistantBubble {{
                background: {assistant_bg};
                border: 1px solid {assistant_border};
                border-radius: 16px;
                border-bottom-left-radius: 4px;
            }}
            
            #messageRole {{
                color: {primary};
            }}
            
            #messageIntent {{
                color: rgba(255, 255, 255, 0.4);
            }}
            
            #messageTime {{
                color: rgba(255, 255, 255, 0.3);
            }}
            
            #messageText {{
                color: #E0E0E0;
                line-height: 1.5;
            }}
            
            #userBubble #messageText {{
                color: #FFFFFF;
            }}
        """)

    def _hex_to_rgb(self, hex_color: str) -> str:
        hex_color = hex_color.lstrip('#')
        r = int(hex_color[0:2], 16)
        g = int(hex_color[2:4], 16)
        b = int(hex_color[4:6], 16)
        return f"{r}, {g}, {b}"
    
    def _hex_to_rgba(self, hex_color: str, alpha: float) -> str:
        hex_color = hex_color.lstrip('#')
        r = int(hex_color[0:2], 16)
        g = int(hex_color[2:4], 16)
        b = int(hex_color[4:6], 16)
        return f"rgba({r}, {g}, {b}, {alpha})"

    def initialize(self) -> None:
        """Initialize panel."""
        # Add welcome message
        self.add_assistant_message("Hello! I'm JARVIS, your personal AI assistant. Say \"Hey Jarvis\" to get started.")

    def add_user_message(self, text: str) -> None:
        """Add user message."""
        timestamp = datetime.now().strftime("%H:%M")
        bubble = MessageBubble(text, is_user=True, timestamp=timestamp)
        self._add_bubble(bubble)

    def add_assistant_message(self, text: str, intent: str = "") -> None:
        """Add assistant message."""
        timestamp = datetime.now().strftime("%H:%M")
        bubble = MessageBubble(text, is_user=False, timestamp=timestamp, intent=intent)
        self._add_bubble(bubble)

    def add_entry(self, entry: Dict) -> None:
        """Add full conversation entry."""
        if entry.get('user'):
            self.add_user_message(entry['user'])
        if entry.get('assistant'):
            self.add_assistant_message(entry['assistant'], entry.get('intent', ''))

    def _add_bubble(self, bubble: MessageBubble) -> None:
        """Add bubble to layout and scroll to bottom."""
        # Insert before stretch
        self.messages_layout.insertWidget(self.messages_layout.count() - 1, bubble)
        
        # Scroll to bottom
        QTimer.singleShot(50, self._scroll_to_bottom)

    def _scroll_to_bottom(self) -> None:
        """Scroll to bottom of conversation."""
        self.scroll_area.verticalScrollBar().setValue(
            self.scroll_area.verticalScrollBar().maximum()
        )

    def clear(self) -> None:
        """Clear conversation."""
        while self.messages_layout.count() > 1:  # Keep stretch
            item = self.messages_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()