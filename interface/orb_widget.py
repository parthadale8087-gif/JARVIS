"""
Orb Widget for JARVIS.
Reactive glowing orb that changes based on voice state.
"""

import math
from typing import Optional

from PySide6.QtWidgets import QWidget
from PySide6.QtCore import (
    Qt, QTimer, QPropertyAnimation, QEasingCurve, QRectF,
    QPointF, Property, QParallelAnimationGroup
)
from PySide6.QtGui import (
    QPainter, QColor, QBrush, QPen, QRadialGradient,
    QLinearGradient, QPainterPath, QFont
)

from application.config_loader import get_config
from application.logging_setup import get_logger

logger = get_logger(__name__)


class OrbWidget(QWidget):
    """Animated orb widget representing JARVIS intelligence core."""

    def __init__(self, config=None):
        super().__init__()
        self.config = config or get_config()
        self.ui_config = self.config.ui
        
        # State
        self._state = "idle"
        self._pulse_phase = 0.0
        self._rotation = 0.0
        self._particles = []
        self._ring_rotation = 0.0
        self._core_size = 0.0
        self._glow_intensity = 0.0
        
        # Colors
        self._setup_colors()
        
        # Animations
        self._setup_animations()
        
        # Timer for continuous animation
        self._animation_timer = QTimer()
        self._animation_timer.timeout.connect(self._update_animation)
        self._animation_timer.start(16)  # ~60 FPS
        
        self.setMinimumSize(200, 200)
        self.setMaximumSize(400, 400)

    def _setup_colors(self) -> None:
        """Set up color scheme based on accent."""
        accent = self.ui_config.accent_color
        
        if accent == "cyan":
            self.primary_color = QColor("#00D4FF")
            self.primary_glow = QColor("#00FFFF")
            self.secondary_color = QColor("#FF6B00")
            self.secondary_glow = QColor("#FFB800")
        elif accent == "amber":
            self.primary_color = QColor("#FF6B00")
            self.primary_glow = QColor("#FFB800")
            self.secondary_color = QColor("#00D4FF")
            self.secondary_glow = QColor("#00FFFF")
        elif accent == "green":
            self.primary_color = QColor("#00FF88")
            self.primary_glow = QColor("#00FFCC")
            self.secondary_color = QColor("#FF6B00")
            self.secondary_glow = QColor("#FFB800")
        else:  # blue
            self.primary_color = QColor("#0088FF")
            self.primary_glow = QColor("#00CCFF")
            self.secondary_color = QColor("#FF6B00")
            self.secondary_glow = QColor("#FFB800")

        # State colors
        self.state_colors = {
            "idle": (self.primary_color, self.primary_glow),
            "wake_word_detected": (self.secondary_color, self.secondary_glow),
            "listening": (self.primary_color, self.primary_glow),
            "understanding": (QColor("#8844FF"), QColor("#AA88FF")),
            "thinking": (QColor("#8844FF"), QColor("#AA88FF")),
            "executing": (QColor("#FF8800"), QColor("#FFCC00")),
            "speaking": (self.secondary_color, self.secondary_glow),
            "followup_listening": (self.primary_color, self.primary_glow),
            "error": (QColor("#FF3344"), QColor("#FF6677")),
            "permission_required": (QColor("#FFAA00"), QColor("#FFDD00")),
        }

    def _setup_animations(self) -> None:
        """Set up property animations."""
        # Pulse animation
        self._pulse_anim = QPropertyAnimation(self, b"pulsePhase")
        self._pulse_anim.setDuration(2000)
        self._pulse_anim.setStartValue(0.0)
        self._pulse_anim.setEndValue(1.0)
        self._pulse_anim.setLoopCount(-1)
        self._pulse_anim.setEasingCurve(QEasingCurve.InOutSine)
        
        # Glow animation
        self._glow_anim = QPropertyAnimation(self, b"glowIntensity")
        self._glow_anim.setDuration(1500)
        self._glow_anim.setStartValue(0.3)
        self._glow_anim.setEndValue(1.0)
        self._glow_anim.setLoopCount(-1)
        self._glow_anim.setEasingCurve(QEasingCurve.InOutSine)
        
        # Core size animation
        self._core_anim = QPropertyAnimation(self, b"coreSize")
        self._core_anim.setDuration(1000)
        self._core_anim.setStartValue(0.5)
        self._core_anim.setEndValue(1.0)
        self._glow_anim.setLoopCount(-1)
        self._core_anim.setEasingCurve(QEasingCurve.InOutSine)

    def initialize(self) -> None:
        """Initialize orb."""
        self._start_idle_animations()

    def _start_idle_animations(self) -> None:
        """Start idle state animations."""
        self._pulse_anim.start()
        self._glow_anim.start()
        self._core_anim.start()

    def set_state(self, state: str) -> None:
        """Change orb state with smooth transition."""
        if state == self._state:
            return
            
        old_state = self._state
        self._state = state
        
        # Stop current animations
        self._pulse_anim.stop()
        self._glow_anim.stop()
        self._core_anim.stop()
        
        # Configure animations for new state
        if state == "idle":
            self._pulse_anim.setDuration(2000)
            self._glow_anim.setDuration(1500)
            self._core_anim.setDuration(1000)
            self._pulse_anim.start()
            self._glow_anim.start()
            self._core_anim.start()
            
        elif state in ("listening", "followup_listening"):
            # Fast pulse for listening
            self._pulse_anim.setDuration(800)
            self._glow_anim.setDuration(600)
            self._pulse_anim.start()
            self._glow_anim.start()
            
        elif state in ("understanding", "thinking"):
            # Slow, thoughtful pulse
            self._pulse_anim.setDuration(3000)
            self._glow_anim.setDuration(2000)
            self._core_anim.setDuration(1500)
            self._pulse_anim.start()
            self._glow_anim.start()
            self._core_anim.start()
            
        elif state == "executing":
            # Rapid pulse
            self._pulse_anim.setDuration(400)
            self._glow_anim.setDuration(300)
            self._pulse_anim.start()
            self._glow_anim.start()
            
        elif state == "speaking":
            # Audio-reactive style (would connect to audio level)
            self._pulse_anim.setDuration(500)
            self._glow_anim.setDuration(400)
            self._pulse_anim.start()
            self._glow_anim.start()
            
        elif state in ("error", "permission_required"):
            # Steady warning glow
            self._pulse_anim.setDuration(1000)
            self._glow_anim.setDuration(800)
            self._pulse_anim.start()
            self._glow_anim.start()
            
        elif state == "wake_word_detected":
            # Brief flash then listening
            self._pulse_anim.setDuration(300)
            self._glow_anim.setDuration(200)
            self._pulse_anim.start()
            self._glow_anim.start()
            
            # Transition to listening after short delay
            QTimer.singleShot(500, lambda: self.set_state("listening") if self._state == "wake_word_detected" else None)

        self.update()

    def _update_animation(self) -> None:
        """Update continuous animation frame."""
        self._rotation += 0.5
        self._ring_rotation += 0.3
        
        # Update particles
        for particle in self._particles:
            particle['life'] -= 0.02
            particle['x'] += particle['vx']
            particle['y'] += particle['vy']
            particle['vy'] += 0.01  # gravity
        
        # Remove dead particles
        self._particles = [p for p in self._particles if p['life'] > 0]
        
        # Add new particles for certain states
        if self._state in ("speaking", "executing") and len(self._particles) < 30:
            import random
            angle = random.uniform(0, 2 * math.pi)
            speed = random.uniform(0.5, 2.0)
            self._particles.append({
                'x': 0, 'y': 0,
                'vx': math.cos(angle) * speed,
                'vy': math.sin(angle) * speed,
                'life': random.uniform(0.5, 1.5),
                'size': random.uniform(2, 6),
                'color': self.primary_color if random.random() > 0.5 else self.secondary_color
            })
        
        self.update()

    def paintEvent(self, event) -> None:
        """Paint the orb."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        
        # Center coordinates
        cx = self.width() / 2
        cy = self.height() / 2
        radius = min(cx, cy) - 10
        
        # Get state colors
        primary, glow = self.state_colors.get(self._state, (self.primary_color, self.primary_glow))
        
        # Draw outer glow rings
        self._draw_glow_rings(painter, cx, cy, radius, primary, glow)
        
        # Draw rotating rings
        self._draw_rotating_rings(painter, cx, cy, radius, primary)
        
        # Draw core
        self._draw_core(painter, cx, cy, radius, primary, glow)
        
        # Draw particles
        self._draw_particles(painter, cx, cy)
        
        # Draw state indicator text
        self._draw_state_text(painter, cx, cy, radius)

    def _draw_glow_rings(self, painter: QPainter, cx: float, cy: float, 
                         radius: float, primary: QColor, glow: QColor) -> None:
        """Draw animated glow rings."""
        num_rings = 3
        for i in range(num_rings):
            ring_radius = radius * (0.9 - i * 0.15) * (0.8 + 0.2 * math.sin(self._pulse_phase * 2 * math.pi + i))
            alpha = int(30 * self._glow_intensity * (1 - i * 0.3))
            
            gradient = QRadialGradient(cx, cy, ring_radius)
            gradient.setColorAt(0, QColor(primary.red(), primary.green(), primary.blue(), 0))
            gradient.setColorAt(0.7, QColor(primary.red(), primary.green(), primary.blue(), alpha // 3))
            gradient.setColorAt(1, QColor(glow.red(), glow.green(), glow.blue(), alpha))
            
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(gradient))
            painter.drawEllipse(QPointF(cx, cy), ring_radius, ring_radius)

    def _draw_rotating_rings(self, painter: QPainter, cx: float, cy: float,
                             radius: float, primary: QColor) -> None:
        """Draw rotating decorative rings."""
        painter.save()
        painter.translate(cx, cy)
        painter.rotate(self._ring_rotation)
        
        pen = QPen(primary)
        pen.setWidth(1)
        pen.setCapStyle(Qt.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        
        # Draw 3 rotating arcs
        for i in range(3):
            arc_radius = radius * (0.6 + i * 0.1)
            start_angle = (self._ring_rotation * 2 + i * 120) % 360
            span = 90 + 30 * math.sin(self._pulse_phase * 4 * math.pi + i)
            
            painter.drawArc(
                QRectF(-arc_radius, -arc_radius, arc_radius * 2, arc_radius * 2),
                int(start_angle * 16), int(span * 16)
            )
        
        painter.restore()

    def _draw_core(self, painter: QPainter, cx: float, cy: float,
                   radius: float, primary: QColor, glow: QColor) -> None:
        """Draw the central core."""
        core_radius = radius * 0.35 * self._core_size
        
        # Core gradient
        gradient = QRadialGradient(cx, cy, core_radius)
        gradient.setColorAt(0, QColor(255, 255, 255, 200))
        gradient.setColorAt(0.3, QColor(primary.red(), primary.green(), primary.blue(), 180))
        gradient.setColorAt(0.7, QColor(primary.red(), primary.green(), primary.blue(), 100))
        gradient.setColorAt(1, QColor(glow.red(), glow.green(), glow.blue(), 50))
        
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(gradient))
        painter.drawEllipse(QPointF(cx, cy), core_radius, core_radius)
        
        # Inner highlight
        highlight_radius = core_radius * 0.6
        highlight_gradient = QRadialGradient(cx - core_radius * 0.2, cy - core_radius * 0.2, highlight_radius)
        highlight_gradient.setColorAt(0, QColor(255, 255, 255, 100))
        highlight_gradient.setColorAt(1, QColor(255, 255, 255, 0))
        painter.setBrush(QBrush(highlight_gradient))
        painter.drawEllipse(QPointF(cx - core_radius * 0.1, cy - core_radius * 0.1), highlight_radius, highlight_radius)

    def _draw_particles(self, painter: QPainter, cx: float, cy: float) -> None:
        """Draw floating particles."""
        for particle in self._particles:
            alpha = int(255 * particle['life'])
            color = QColor(particle['color'])
            color.setAlpha(alpha)
            
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(color))
            
            px = cx + particle['x'] * 50
            py = cy + particle['y'] * 50
            size = particle['size'] * particle['life']
            
            painter.drawEllipse(QPointF(px, py), size, size)

    def _draw_state_text(self, painter: QPainter, cx: float, cy: float, radius: float) -> None:
        """Draw state indicator text."""
        state_labels = {
            "idle": "JARVIS",
            "wake_word_detected": "●",
            "listening": "◉ LISTENING",
            "understanding": "⟳ UNDERSTANDING",
            "thinking": "⟳ THINKING",
            "executing": "⚡ EXECUTING",
            "speaking": "◈ SPEAKING",
            "followup_listening": "◉ AWAITING",
            "error": "✗ ERROR",
            "permission_required": "⚠ PERMISSION",
        }
        
        text = state_labels.get(self._state, "JARVIS")
        
        font = QFont(self.ui_config.font_family, 11 if len(text) > 10 else 16, QFont.Medium)
        painter.setFont(font)
        
        primary, _ = self.state_colors.get(self._state, (self.primary_color, self.primary_glow))
        painter.setPen(primary)
        
        text_rect = painter.fontMetrics().boundingRect(text)
        painter.drawText(
            QRectF(cx - text_rect.width() / 2, cy + radius * 0.6, text_rect.width(), text_rect.height()),
            Qt.AlignCenter, text
        )

    # Property getters/setters for animations
    def get_pulse_phase(self) -> float:
        return self._pulse_phase

    def set_pulse_phase(self, value: float) -> None:
        self._pulse_phase = value
        self.update()

    def get_glow_intensity(self) -> float:
        return self._glow_intensity

    def set_glow_intensity(self, value: float) -> None:
        self._glow_intensity = value
        self.update()

    def get_core_size(self) -> float:
        return self._core_size

    def set_core_size(self, value: float) -> None:
        self._core_size = value
        self.update()

    pulsePhase = Property(float, get_pulse_phase, set_pulse_phase)
    glowIntensity = Property(float, get_glow_intensity, set_glow_intensity)
    coreSize = Property(float, get_core_size, set_core_size)