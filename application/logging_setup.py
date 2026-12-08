"""
Logging configuration for JARVIS.
Provides structured logging with file rotation and console output.
"""

import logging
import logging.handlers
import sys
from pathlib import Path
from typing import Optional

from application.config_loader import get_config


def setup_logging(log_level: Optional[str] = None, log_file: Optional[str] = None) -> logging.Logger:
    """
    Set up JARVIS logging with file rotation and console output.
    
    Args:
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_file: Path to log file. If None, uses default location.
    
    Returns:
        Configured root logger
    """
    config = get_config()
    level = log_level or config.security.log_level
    numeric_level = getattr(logging, level.upper(), logging.INFO)

    # Create logger
    logger = logging.getLogger('jarvis')
    logger.setLevel(numeric_level)
    logger.handlers.clear()  # Clear any existing handlers

    # Create formatters
    detailed_formatter = logging.Formatter(
        '%(asctime)s | %(levelname)-8s | %(name)s | %(funcName)s:%(lineno)d | %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    simple_formatter = logging.Formatter(
        '%(asctime)s | %(levelname)-8s | %(message)s',
        datefmt='%H:%M:%S'
    )

    # Console handler (simple format)
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(numeric_level)
    console_handler.setFormatter(simple_formatter)
    logger.addHandler(console_handler)

    # File handler (detailed format with rotation)
    if log_file is None:
        log_dir = Path.home() / 'Library' / 'Logs' / 'JARVIS'
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = str(log_dir / 'jarvis.log')

    file_handler = logging.handlers.RotatingFileHandler(
        log_file,
        maxBytes=10 * 1024 * 1024,  # 10 MB
        backupCount=5,
        encoding='utf-8'
    )
    file_handler.setLevel(numeric_level)
    file_handler.setFormatter(detailed_formatter)
    logger.addHandler(file_handler)

    # Error file handler (ERROR and above only)
    error_log_file = str(Path(log_file).with_name('jarvis_error.log'))
    error_handler = logging.handlers.RotatingFileHandler(
        error_log_file,
        maxBytes=5 * 1024 * 1024,  # 5 MB
        backupCount=3,
        encoding='utf-8'
    )
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(detailed_formatter)
    logger.addHandler(error_handler)

    # Prevent propagation to root logger
    logger.propagate = False

    return logger


def get_logger(name: str) -> logging.Logger:
    """Get a logger instance for a module."""
    return logging.getLogger(f'jarvis.{name}')


class LogCapture:
    """Context manager to capture logs for testing."""
    
    def __init__(self, logger_name: str = 'jarvis', level: int = logging.DEBUG):
        self.logger = logging.getLogger(logger_name)
        self.level = level
        self.records = []
        self.handler = logging.Handler()
        self.handler.handle = self.records.append
        self.original_level = self.logger.level
        self.original_handlers = self.logger.handlers[:]

    def __enter__(self):
        self.logger.setLevel(self.level)
        self.logger.handlers.clear()
        self.logger.addHandler(self.handler)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.logger.handlers.clear()
        for h in self.original_handlers:
            self.logger.addHandler(h)
        self.logger.setLevel(self.original_level)

    def get_messages(self, level: Optional[int] = None) -> list:
        """Get captured log messages, optionally filtered by level."""
        if level is None:
            return [r.getMessage() for r in self.records]
        return [r.getMessage() for r in self.records if r.levelno >= level]