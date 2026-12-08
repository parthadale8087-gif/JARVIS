"""
Command Input for JARVIS.
Bottom input field with microphone button and voice state indication.
"""

from typing import Optional

from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QLineEdit, QPushButton, QLabel,
    QSizePolicy
)
from PySide6.QtCore import Qt, Signal, QTimer, QPropertyAnimation, QEasingCurve, QRect, Property
from PySide6.QtGui import QFont, QIcon, QPixmap, QPainter, QColor, QPainterPath, QPen

from application.config_loader import get_config
from application.logging_setup import get_logger

logger = get_logger(__name__)


class MicButton(QPushButton):
    """Animated microphone button."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(48, 48)
        self.setCursor(Qt.PointingHandCursor)
        self.setObjectName("micButton")
        self._state = "idle"
        self._pulse = 0.0
        
        # Pulse animation
        self._pulse_anim = QPropertyAnimation(self, b"pulse")
        self._pulse_anim.setDuration(1000)
        self._pulse_anim.setStartValue(0.0)
        self._pulse_anim.setEndValue(1.0)
        self._pulse_anim.setLoopCount(-1)
        self._pulse_anim.setEasingCurve(QEasingCurve.InOutSine)

    def set_state(self, state: str) -> None:
        """Set microphone state."""
        self._state = state
        
        if state in ("listening", "followup_listening", "wake_word_detected"):
            self._pulse_anim.start()
        elif state == "speaking":
            self._pulse_anim.start()
        else:
            self._pulse_anim.stop()
            self._pulse = 0.0
        
        self.update()

    def get_pulse(self) -> float:
        return self._pulse

    def set_pulse(self, value: float) -> None:
        self._pulse = value
        self.update()

    pulse = Property(float, get_pulse, set_pulse)

    def paintEvent(self, event):
        """Custom paint for microphone icon with state."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        
        cx = self.width() / 2
        cy = self.height() / 2
        size = min(self.width(), self.height()) * 0.5
        
        # State colors
        if self._state in ("listening", "followup_listening", "wake_word_detected"):
            color = QColor("#00D4FF")
            glow_color = QColor("#00FFFF")
        elif self._state == "speaking":
            color = QColor("#FF6B00")
            glow_color = QColor("#FFB800")
        elif self._state in ("error", "permission_required"):
            color = QColor("#FF3344")
            glow_color = QColor("#FF6677")
        else:
            color = QColor("#888888")
            glow_color = QColor("#AAAAAA")
        
        # Draw button background
        painter.setBrush(QColor("#1A1F2E"))
        painter.setPen(QPen(QColor("#00D4FF40"), 1))
        painter.drawRoundedRect(self.rect().adjusted(2, 2, -2, -2), 22, 22)
        
        # Draw pulsing glow when active
        if self._pulse > 0 and self._state not in ("idle",):
            glow_radius = size * (1.0 + 0.3 * self._pulse)
            gradient = QPainterPath()
            gradient.addEllipse(QRectF(cx - glow_radius, cy - glow_radius, glow_radius * 2, glow_radius * 2))
            
            glow = QColor(glow_color)
            glow.setAlpha(int(50 * self._pulse))
            painter.fillPath(gradient, glow)
        
        # Draw microphone icon
        painter.setPen(QPen(color, 2.5, Qt.RoundCap, Qt.RoundJoin))
        painter.setBrush(Qt.NoBrush)
        
        # Mic body
        mic_width = size * 0.4
        mic_height = size * 0.5
        mic_x = cx - mic_width / 2
        mic_y = cy - mic_height / 2 - size * 0.1
        
        path = QPainterPath()
        path.addRoundedRect(QRectF(mic_x, mic_y, mic_width, mic_height), size * 0.1, size * 0.1)
        painter.drawPath(path)
        
        # Mic stand
        stand_y = mic_y + mic_height
        painter.drawLine(QPointF(cx, stand_y), QPointF(cx, stand_y + size * 0.25))
        
        # Base
        base_width = size * 0.6
        base_y = stand_y + size * 0.25
        painter.drawLine(
            QPointF(cx - base_width / 2, base_y),
            QPointF(cx + base_width / 2, base_y)
        )
        
        # Sound waves when listening/speaking
        if self._state in ("listening", "followup_listening", "speaking"):
            for i in range(3):
                wave_radius = size * (0.6 + i * 0.15 + self._pulse * 0.3)
                alpha = int(150 * (1 - self._pulse) * (1 - i * 0.3))
                wave_color = QColor(color)
                wave_color.setAlpha(alpha)
                painter.setPen(QPen(wave_color, 1.5, Qt.RoundCap))
                
                # Draw arc
                start_angle = 30 + i * 5
                span = 120 - i * 10
                painter.drawArc(
                    QRectF(cx - wave_radius, cy - wave_radius * 0.5, wave_radius * 2, wave_radius),
                    start_angle * 16, span * 16
                )


class CommandInput(QWidget):
    """Bottom command input with mic button."""

    command_submitted = Signal(str)

    def __init__(self, config):
        super().__init__()
        self.config = config
        self.ui_config = config.ui
        self._state = "idle"
        self._setup_ui()

    def _setup_ui(self) -> None:
        """Set up command input UI."""
        self.setObjectName("commandInput")
        self.setFixedHeight(80)
        
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 8, 16, 8)
        layout.setSpacing(12)
        
        # State indicator
        self.state_indicator = QLabel("●")
        self.state_indicator.setObjectName("stateIndicator")
        self.state_indicator.setFixedWidth(20)
        self.state_indicator.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.state_indicator)
        
        # Text input
        self.input_field = QLineEdit()
        self.input_field.setObjectName("inputField")
        self.input_field.setPlaceholderText("Type a command or press mic button...")
        self.input_field.setFont(QFont(self.ui_config.font_family, 13))
        self.input_field.returnPressed.connect(self._submit)
        layout.addWidget(self.input_field, stretch=1)
        
        # Mic button
        self.mic_button = MicButton()
        self.mic_button.clicked.connect(self._on_mic_clicked)
        layout.addWidget(self.mic_button)
        
        # Send button
        self.send_button = QPushButton("Send")
        self.send_button.setObjectName("sendButton")
        self.send_button.setFixedWidth(80)
        self.send_button.setCursor(Qt.PointingHandCursor)
        self.send_button.clicked.connect(self._submit)
        layout.addWidget(self.send_button)
        
        self._apply_styles()

    def _apply_styles(self) -> None:
        """Apply input styles."""
        accent = self.ui_config.accent_color
        if accent == "cyan":
            primary = "#00D4FF"
        elif accent == "amber":
            primary = "#FF6B00"
        elif accent == "green":
            primary = "#00FF88"
        else:
            primary = "#0088FF"

        primary_rgba_20 = self._hex_to_rgba(primary, 0.2)
        primary_rgba_30 = self._hex_to_rgba(primary, 0.3)
        primary_rgba_40 = self._hex_to_rgba(primary, 0.4)

        self.setStyleSheet(f"""
            #commandInput {{
                background: rgba(10, 14, 23, 0.9);
                border-top: 1px solid {primary_rgba_30};
                border-bottom-left-radius: {self.ui_config.corner_radius}px;
                border-bottom-right-radius: {self.ui_config.corner_radius}px;
            }}
            
            #stateIndicator {{
                color: {primary};
                font-size: 14px;
            }}
            
            #inputField {{
                background: rgba(255, 255, 255, 0.05);
                border: 1px solid {primary_rgba_40};
                border-radius: 10px;
                color: #FFFFFF;
                padding: 10px 16px;
                font-size: 13px;
            }}
            
            #inputField:focus {{
                border: 1px solid {primary};
                background: rgba(255, 255, 255, 0.08);
            }}
            
            #inputField::placeholder {{
                color: rgba(255, 255, 255, 0.3);
            }}
            
            #sendButton {{
                background: {primary};
                border: none;
                border-radius: 8px;
                color: #0A0E17;
                font-weight: 600;
                font-size: 13px;
                padding: 8px;
            }}
            
            #sendButton:hover {{
                background: {primary}DD;
            }}
            
            #sendButton:pressed {{
                background: {primary}AA;
            }}
            
            #micButton {{
                background: transparent;
                border: none;
            }}
            
            #micButton:hover {{
                background: {primary_rgba_20};
                border-radius: 24px;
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

    def _submit(self) -> None:
        """Submit command."""
        text = self.input_field.text().strip()
        if text:
            self.command_submitted.emit(text)

    def _on_mic_clicked(self) -> None:
        """Handle mic button click - toggle push-to-talk."""
        voice = self.parent().subsystems.get('voice') if self.parent() else None
        if voice:
            if self._state == "idle":
                self.set_state("listening")
                # Start listening
            else:
                self.set_state("idle")
                # Stop listening

    def set_state(self, state: str) -> None:
        """Update input state."""
        self._state = state
        self.mic_button.set_state(state)
        
        # Update state indicator
        state_colors = {
            "idle": "#888888",
            "wake_word_detected": "#FF6B00",
            "listening": "#00D4FF",
            "understanding": "#8844FF",
            "thinking": "#8844FF",
            "executing": "#FF8800",
            "speaking": "#FF6B00",
            "followup_listening": "#00D4FF",
            "error": "#FF3344",
            "permission_required": "#FFAA00",
        }
        color = state_colors.get(state, "#888888")
        self.state_indicator.setStyleSheet(f"color: {color}; font-size: 14px;")
        
        # Update placeholder
        placeholders = {
            "idle": "Type a command or press mic button...",
            "listening": "Listening...",
            "followup_listening": "Awaiting follow-up...",
            "speaking": "Speaking...",
            "thinking": "Thinking...",
            "executing": "Executing...",
        }
        self.input_field.setPlaceholderText(placeholders.get(state, "Type a command..."))

    def clear(self) -> None:
        """Clear input field."""
        self.input_field.clear()

    def initialize(self) -> None:
        """Initialize input."""
        self.input_field.setFocus()