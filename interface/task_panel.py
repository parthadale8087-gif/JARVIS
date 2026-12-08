"""
Task Panel for JARVIS.
Shows running tasks, active application, music info, system activity.
"""

from typing import Dict, Any, List

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QFrame, QProgressBar,
    QScrollArea, QSizePolicy
)
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont

from application.config_loader import get_config
from application.logging_setup import get_logger

logger = get_logger(__name__)


class TaskItem(QFrame):
    """Individual task item."""

    def __init__(self, task: Dict):
        super().__init__()
        self.task_id = task.get('id', '')
        self.setObjectName("taskItem")
        self.setFrameShape(QFrame.NoFrame)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)
        
        # Header
        header_layout = QVBoxLayout()
        
        self.name_label = QLabel(task.get('name', 'Unknown Task'))
        self.name_label.setObjectName("taskName")
        self.name_label.setFont(QFont("SF Pro Display", 11, QFont.Medium))
        header_layout.addWidget(self.name_label)
        
        self.status_label = QLabel(task.get('status', 'Pending'))
        self.status_label.setObjectName("taskStatus")
        self.status_label.setFont(QFont("SF Pro Display", 9))
        header_layout.addWidget(self.status_label)
        
        layout.addLayout(header_layout)
        
        # Progress bar
        self.progress = QProgressBar()
        self.progress.setObjectName("taskProgress")
        self.progress.setRange(0, 100)
        self.progress.setValue(task.get('progress', 0))
        self.progress.setTextVisible(True)
        self.progress.setFormat("%p%")
        layout.addWidget(self.progress)
        
        # Details
        self.details_label = QLabel(task.get('details', ''))
        self.details_label.setObjectName("taskDetails")
        self.details_label.setFont(QFont("SF Pro Display", 9))
        self.details_label.setWordWrap(True)
        layout.addWidget(self.details_label)

    def update(self, updates: Dict) -> None:
        """Update task display."""
        if 'name' in updates:
            self.name_label.setText(updates['name'])
        if 'status' in updates:
            self.status_label.setText(updates['status'])
        if 'progress' in updates:
            self.progress.setValue(updates['progress'])
        if 'details' in updates:
            self.details_label.setText(updates['details'])


class TaskPanel(QWidget):
    """Right panel showing tasks and system info."""

    def __init__(self, config):
        super().__init__()
        self.config = config
        self.ui_config = config.ui
        self._tasks: Dict[str, TaskItem] = {}
        self._setup_ui()

    def _setup_ui(self) -> None:
        """Set up task panel UI."""
        self.setObjectName("taskPanel")
        self.setFixedWidth(self.ui_config.right_panel_width)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        # Header
        header = QLabel("Active Tasks")
        header.setObjectName("panelHeader")
        header.setFont(QFont(self.ui_config.font_family, 14, QFont.Bold))
        layout.addWidget(header)
        
        # Scroll area for tasks
        self.scroll_area = QScrollArea()
        self.scroll_area.setObjectName("taskScroll")
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll_area.setFrameShape(QFrame.NoFrame)
        
        self.tasks_container = QWidget()
        self.tasks_container.setObjectName("tasksContainer")
        self.tasks_layout = QVBoxLayout(self.tasks_container)
        self.tasks_layout.setContentsMargins(16, 16, 16, 16)
        self.tasks_layout.setSpacing(12)
        self.tasks_layout.addStretch()
        
        self.scroll_area.setWidget(self.tasks_container)
        layout.addWidget(self.scroll_area, stretch=1)
        
        # System info section
        self._setup_system_info(layout)
        
        self._apply_styles()

    def _setup_system_info(self, layout: QVBoxLayout) -> None:
        """Add system info at bottom."""
        # Separator
        separator = QFrame()
        separator.setFrameShape(QFrame.HLine)
        separator.setObjectName("separator")
        layout.addWidget(separator)
        
        # Active app
        self.active_app_label = QLabel("Active App: —")
        self.active_app_label.setObjectName("sysInfoLabel")
        layout.addWidget(self.active_app_label)
        
        # Music info
        self.music_label = QLabel("Music: Nothing playing")
        self.music_label.setObjectName("sysInfoLabel")
        layout.addWidget(self.music_label)
        
        # System stats
        self.cpu_label = QLabel("CPU: —%")
        self.cpu_label.setObjectName("sysInfoLabel")
        layout.addWidget(self.cpu_label)
        
        self.memory_label = QLabel("Memory: —%")
        self.memory_label.setObjectName("sysInfoLabel")
        layout.addWidget(self.memory_label)

    def _apply_styles(self) -> None:
        """Apply task panel styles."""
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
        primary_rgba_30 = self._hex_to_rgba(primary, 0.3)
        primary_rgba_40 = self._hex_to_rgba(primary, 0.4)

        self.setStyleSheet(f"""
            #taskPanel {{
                background: rgba(13, 17, 23, 0.8);
                border-left: 1px solid {primary_rgba_30};
            }}
            
            #panelHeader {{
                color: {primary};
                padding: 16px;
                border-bottom: 1px solid {primary_rgba_30};
            }}
            
            #taskScroll {{
                background: transparent;
                border: none;
            }}
            
            #tasksContainer {{
                background: transparent;
            }}
            
            #taskItem {{
                background: rgba(255, 255, 255, 0.03);
                border: 1px solid {primary_rgba_20};
                border-radius: 10px;
            }}
            
            #taskName {{
                color: #FFFFFF;
            }}
            
            #taskStatus {{
                color: {primary};
            }}
            
            #taskProgress {{
                background: rgba(0, 0, 0, 0.3);
                border: 1px solid {primary_rgba_40};
                border-radius: 4px;
                text-align: center;
                color: {primary};
                height: 16px;
            }}
            
            #taskProgress::chunk {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 {primary}, stop:1 {primary}AA);
                border-radius: 3px;
            }}
            
            #taskDetails {{
                color: rgba(255, 255, 255, 0.6);
            }}
            
            #separator {{
                background: {primary_rgba_30};
                max-height: 1px;
                margin: 8px 16px;
            }}
            
            #sysInfoLabel {{
                color: rgba(255, 255, 255, 0.7);
                font-size: 11px;
                padding: 4px 16px;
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
        # Start system info updates
        self._sys_timer = QTimer()
        self._sys_timer.timeout.connect(self._update_system_info)
        self._sys_timer.start(5000)

    def _update_system_info(self) -> None:
        """Update system info labels."""
        import psutil
        try:
            cpu = psutil.cpu_percent()
            mem = psutil.virtual_memory().percent
            self.cpu_label.setText(f"CPU: {cpu:.0f}%")
            self.memory_label.setText(f"Memory: {mem:.0f}%")
        except Exception:
            pass

    def add_task(self, task: Dict) -> None:
        """Add a task."""
        task_id = task.get('id', '')
        if task_id in self._tasks:
            return
            
        item = TaskItem(task)
        self._tasks[task_id] = item
        self.tasks_layout.insertWidget(self.tasks_layout.count() - 1, item)

    def update_task(self, task_id: str, updates: Dict) -> None:
        """Update a task."""
        if task_id in self._tasks:
            self._tasks[task_id].update(updates)
            
            # Remove completed tasks after delay
            if updates.get('status') in ('Completed', 'Failed'):
                QTimer.singleShot(3000, lambda: self.remove_task(task_id))

    def remove_task(self, task_id: str) -> None:
        """Remove a task."""
        if task_id in self._tasks:
            item = self._tasks.pop(task_id)
            item.deleteLater()

    def set_active_app(self, app_name: str) -> None:
        """Set active application."""
        self.active_app_label.setText(f"Active App: {app_name}")

    def set_music_info(self, title: str, artist: str = "", playing: bool = False) -> None:
        """Set music info."""
        if playing and title:
            self.music_label.setText(f"🎵 {title}" + (f" — {artist}" if artist else ""))
        else:
            self.music_label.setText("Music: Nothing playing")