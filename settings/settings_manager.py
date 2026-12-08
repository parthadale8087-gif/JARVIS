"""
Settings Manager for JARVIS.
Handles runtime settings changes and persistence.
"""

import yaml
from pathlib import Path
from typing import Any, Dict, Optional

from application.config_loader import get_config, ConfigLoader, JARVISConfig
from application.logging_setup import get_logger

logger = get_logger(__name__)


class SettingsManager:
    """Manages JARVIS settings at runtime."""

    def __init__(self, config=None):
        self.config = config or get_config()
        self._config_loader = ConfigLoader()
        self._callbacks = {}

    def get_all(self) -> JARVISConfig:
        """Get all settings."""
        return self.config

    def get_section(self, section: str) -> Any:
        """Get a settings section."""
        return getattr(self.config, section, None)

    def get_value(self, section: str, key: str, default: Any = None) -> Any:
        """Get a specific setting value."""
        section_obj = getattr(self.config, section, None)
        if section_obj and hasattr(section_obj, key):
            return getattr(section_obj, key)
        return default

    def set_value(self, section: str, key: str, value: Any) -> bool:
        """Set a setting value at runtime."""
        section_obj = getattr(self.config, section, None)
        if section_obj and hasattr(section_obj, key):
            old_value = getattr(section_obj, key)
            setattr(section_obj, key, value)
            
            # Notify callbacks
            for callback in self._callbacks.get(f"{section}.{key}", []):
                try:
                    callback(old_value, value)
                except Exception as e:
                    logger.error(f"Settings callback error: {e}")
            
            logger.info(f"Setting changed: {section}.{key} = {value}")
            return True
        return False

    def register_callback(self, section: str, key: str, callback) -> None:
        """Register a callback for setting changes."""
        key_name = f"{section}.{key}"
        if key_name not in self._callbacks:
            self._callbacks[key_name] = []
        self._callbacks[key_name].append(callback)

    def save_to_file(self, path: Optional[str] = None) -> bool:
        """Save current settings to YAML file."""
        if path is None:
            path = str(Path(__file__).parent.parent / 'config' / 'default.yaml')
        
        try:
            # Convert config to dict
            config_dict = self._config_to_dict(self.config)
            
            with open(path, 'w') as f:
                yaml.dump(config_dict, f, default_flow_style=False, sort_keys=False)
            
            logger.info(f"Settings saved to {path}")
            return True
        except Exception as e:
            logger.error(f"Failed to save settings: {e}")
            return False

    def _config_to_dict(self, config: JARVISConfig) -> Dict:
        """Convert config object to dictionary."""
        def obj_to_dict(obj):
            if hasattr(obj, '__dataclass_fields__'):
                result = {}
                for field_name in obj.__dataclass_fields__:
                    value = getattr(obj, field_name)
                    result[field_name] = obj_to_dict(value)
                return result
            elif isinstance(obj, (list, tuple)):
                return [obj_to_dict(v) for v in obj]
            elif isinstance(obj, dict):
                return {k: obj_to_dict(v) for k, v in obj.items()}
            else:
                return obj
        
        return obj_to_dict(config)

    def export_settings(self, path: str) -> bool:
        """Export settings to a file (for backup)."""
        return self.save_to_file(path)

    def import_settings(self, path: str) -> bool:
        """Import settings from a file."""
        try:
            with open(path, 'r') as f:
                imported = yaml.safe_load(f)
            
            # Apply imported settings
            for section_name, section_data in imported.items():
                if hasattr(self.config, section_name):
                    section_obj = getattr(self.config, section_name)
                    for key, value in section_data.items():
                        if hasattr(section_obj, key):
                            setattr(section_obj, key, value)
            
            logger.info(f"Settings imported from {path}")
            return True
        except Exception as e:
            logger.error(f"Failed to import settings: {e}")
            return False

    def reset_to_defaults(self) -> bool:
        """Reset all settings to defaults."""
        try:
            self._config_loader._config = None
            new_config = self._config_loader.load()
            self.config = new_config
            logger.info("Settings reset to defaults")
            return True
        except Exception as e:
            logger.error(f"Failed to reset settings: {e}")
            return False

    def get_available_voices(self) -> list:
        """Get available TTS voices."""
        # This would query the active TTS engine
        return [
            'af_heart', 'af_bella', 'af_nicole', 'af_aoede', 'af_kore',
            'am_michael', 'am_fenrir', 'am_puck', 'am_echo', 'am_eric', 'am_liam', 'am_onyx'
        ]

    def get_available_themes(self) -> list:
        """Get available UI themes."""
        return ['ironman', 'dark', 'light']

    def get_available_accent_colors(self) -> list:
        """Get available accent colors."""
        return ['cyan', 'amber', 'green', 'blue', 'purple', 'pink']