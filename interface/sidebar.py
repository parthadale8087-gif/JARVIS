"""
Sidebar for JARVIS.
Navigation panel with modules: Home, Conversation, Apps, Browser, Music, Files, Memory, Automations, Settings.
"""

from typing import Dict, Any, Callable
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QPushButton, QFrame,
    QSizePolicy, QButtonGroup
)
from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtGui import QFont, QIcon, QPixmap, QPainter, QColor

from application.config_loader import get_config
from application.logging_setup import get_logger

logger = get_logger(__name__)


class SidebarButton(QPushButton):
    """Custom sidebar button with icon and text."""
    
    def __init__(self, text: str, icon_name: str = "", checkable: bool = True):
        super().__init__()
        self.setText(text)
        self.setCheckable(checkable)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(48)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._icon_name = icon_name
        
    def paintEvent(self, event):
        """Custom paint for icon."""
        super().paintEvent(event)
        # Could add custom icon rendering here


class Sidebar(QWidget):
    """Left sidebar navigation."""

    navigation_changed = Signal(str)  # Emits module name

    MODULES = [
        ("home", "Home", "🏠"),
        ("conversation", "Conversation", "💬"),
        ("applications", "Applications", "📱"),
        ("browser", "Browser", "🌐"),
        ("music", "Music", "🎵"),
        ("files", "Files", "📁"),
        ("memory", "Memory", "🧠"),
        ("automations", "Automations", "⚙️"),
        ("settings", "Settings", "⚙️"),
    ]

    def __init__(self, config, subsystems: Dict):
        super().__init__()
        self.config = config
        self.subsystems = subsystems
        self.ui_config = config.ui
        self._buttons: Dict[str, SidebarButton] = {}
        self._current_module = "home"
        self._setup_ui()

    def _setup_ui(self) -> None:
        """Set up sidebar UI."""
        self.setObjectName("sidebar")
        self.setFixedWidth(self.ui_config.sidebar_width)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 16, 8, 16)
        layout.setSpacing(4)
        
        # Logo/Title
        title = QLabel("JARVIS")
        title.setObjectName("sidebarTitle")
        title.setAlignment(Qt.AlignCenter)
        title.setFont(QFont(self.ui_config.font_family, 20, QFont.Bold))
        layout.addWidget(title)
        
        # Version
        version = QLabel("v1.0.0")
        version.setObjectName("sidebarVersion")
        version.setAlignment(Qt.AlignCenter)
        layout.addWidget(version)
        
        layout.addSpacing(24)
        
        # Navigation buttons
        self._button_group = QButtonGroup(self)
        self._button_group.setExclusive(True)
        
        for module_id, label, icon in self.MODULES:
            btn = SidebarButton(f"  {icon}  {label}")
            btn.setObjectName(f"nav_{module_id}")
            btn.clicked.connect(lambda checked, m=module_id: self._on_nav_clicked(m))
            self._button_group.addButton(btn)
            self._buttons[module_id] = btn
            layout.addWidget(btn)
        
        layout.addStretch()
        
        # Status indicators at bottom
        self._setup_status_indicators(layout)
        
        # Apply styles
        self._apply_styles()
        
        # Select home by default
        self._buttons["home"].setChecked(True)

    def _setup_status_indicators(self, layout: QVBoxLayout) -> None:
        """Add status indicators at bottom."""
        # Microphone status
        self.mic_indicator = QLabel("🎤 Mic: Ready")
        self.mic_indicator.setObjectName("statusIndicator")
        layout.addWidget(self.mic_indicator)
        
        # Connection status
        self.connection_indicator = QLabel("🔗 Local Mode")
        self.connection_indicator.setObjectName("statusIndicator")
        layout.addWidget(self.connection_indicator)

    def _apply_styles(self) -> None:
        """Apply sidebar styles."""
        accent = self.ui_config.accent_color
        if accent == "cyan":
            primary = "#00D4FF"
        elif accent == "amber":
            primary = "#FF6B00"
        elif accent == "green":
            primary = "#00FF88"
        else:
            primary = "#0088FF"

        primary_rgba_10 = self._hex_to_rgba(primary, 0.1)
        primary_rgba_20 = self._hex_to_rgba(primary, 0.2)
        primary_rgba_40 = self._hex_to_rgba(primary, 0.4)
        primary_rgba_25 = self._hex_to_rgba(primary, 0.25)

        self.setStyleSheet(f"""
            #sidebar {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #0A0E17, stop:1 #0D1117);
                border-right: 1px solid {primary_rgba_40};
            }}
            
            #sidebarTitle {{
                color: {primary};
                letter-spacing: 3px;
                padding: 8px;
            }}
            
            #sidebarVersion {{
                color: rgba(255, 255, 255, 0.4);
                font-size: 11px;
            }}
            
            QPushButton[checkable="true"] {{
                background: transparent;
                border: none;
                border-radius: 8px;
                color: rgba(255, 255, 255, 0.7);
                font-size: 13px;
                font-weight: 500;
                text-align: left;
                padding: 12px 16px;
            }}
            
            QPushButton[checkable="true"]:hover {{
                background: {primary_rgba_20};
                color: white;
            }}
            
            QPushButton[checkable="true"]:checked {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 {primary_rgba_40}, stop:1 {primary_rgba_10});
                color: {primary};
                border-left: 3px solid {primary};
            }}
            
            #statusIndicator {{
                color: rgba(255, 255, 255, 0.5);
                font-size: 11px;
                padding: 8px 16px;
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

    def _on_nav_clicked(self, module_id: str) -> None:
        """Handle navigation click."""
        if module_id != self._current_module:
            self._current_module = module_id
            self.navigation_changed.emit(module_id)

    def initialize(self) -> None:
        """Initialize sidebar."""
        pass

    def set_mic_status(self, status: str) -> None:
        """Update microphone status."""
        self.mic_indicator.setText(f"🎤 Mic: {status}")

    def set_connection_status(self, status: str) -> None:
        """Update connection status."""
        self.connection_indicator.setText(f"🔗 {status}")