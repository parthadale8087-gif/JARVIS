"""
Configuration loader for JARVIS.
Loads settings from YAML with environment variable overrides.
"""

import os
import yaml
from pathlib import Path
from typing import Any, Dict, Optional
from dataclasses import dataclass, field


@dataclass
class AudioConfig:
    sample_rate: int = 16000
    channels: int = 1
    chunk_size: int = 1024
    vad_threshold: float = 0.5
    silence_duration: float = 1.5
    wake_word_sensitivity: float = 0.7
    input_device: Optional[int] = None
    output_device: Optional[int] = None
    echo_cancellation: bool = True
    noise_suppression: bool = True


@dataclass
class SpeechRecognitionConfig:
    engine: str = "whisper"
    model_size: str = "base"
    language: str = "en"
    compute_type: str = "float16"
    device: str = "auto"


@dataclass
class SpeechSynthesisConfig:
    engine: str = "kokoro"
    voice: str = "af_heart"
    speed: float = 1.0
    volume: float = 0.9


@dataclass
class LLMConfig:
    provider: str = "ollama"
    model: str = "llama3.2:3b"
    base_url: str = "http://localhost:11434"
    temperature: float = 0.3
    max_tokens: int = 2048
    timeout: int = 30
    use_for_simple_commands: bool = False
    api_key: str = ""


@dataclass
class BrowserConfig:
    default: str = "brave"
    brave_profile: str = "Default"
    automation_port: int = 9222
    headless: bool = False


@dataclass
class MusicConfig:
    preferred_service: str = "youtube_music"
    search_limit: int = 10
    fuzzy_match_threshold: float = 0.75
    auto_play_first_result: bool = False
    confirm_ambiguous: bool = True


@dataclass
class MacControlConfig:
    require_confirmation_for: list = field(default_factory=lambda: [
        "delete", "move_to_trash", "system_shutdown", "system_restart"
    ])
    accessibility_check_interval: int = 5


@dataclass
class MemoryConfig:
    database_path: str = "~/Library/Application Support/JARVIS/memory.db"
    max_conversation_history: int = 100
    max_long_term_memories: int = 1000
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"


@dataclass
class UIConfig:
    theme: str = "ironman"
    accent_color: str = "cyan"
    orb_style: str = "reactive"
    animations_enabled: bool = True
    window_opacity: float = 0.95
    corner_radius: int = 16
    font_family: str = "SF Pro Display, -apple-system, BlinkMacSystemFont, sans-serif"
    font_size: int = 14
    sidebar_width: int = 280
    right_panel_width: int = 320


@dataclass
class SecurityConfig:
    keychain_service: str = "JARVIS"
    encrypt_memory: bool = True
    log_commands: bool = True
    log_level: str = "INFO"


@dataclass
class PermissionsConfig:
    microphone: bool = True
    accessibility: bool = True
    screen_recording: bool = True
    automation: bool = True
    full_disk_access: bool = False


@dataclass
class HotkeysConfig:
    toggle_window: str = "cmd+shift+j"
    push_to_talk: str = "cmd+shift+space"
    cancel_command: str = "escape"


@dataclass
class AssistantConfig:
    name: str = "JARVIS"
    wake_phrases: list = field(default_factory=lambda: ["hey jarvis", "hello jarvis"])
    followup_timeout: int = 15
    response_language: str = "en"


@dataclass
class JARVISConfig:
    assistant: AssistantConfig = field(default_factory=AssistantConfig)
    audio: AudioConfig = field(default_factory=AudioConfig)
    speech_recognition: SpeechRecognitionConfig = field(default_factory=SpeechRecognitionConfig)
    speech_synthesis: SpeechSynthesisConfig = field(default_factory=SpeechSynthesisConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    browser: BrowserConfig = field(default_factory=BrowserConfig)
    music: MusicConfig = field(default_factory=MusicConfig)
    mac_control: MacControlConfig = field(default_factory=MacControlConfig)
    memory: MemoryConfig = field(default_factory=MemoryConfig)
    ui: UIConfig = field(default_factory=UIConfig)
    security: SecurityConfig = field(default_factory=SecurityConfig)
    permissions: PermissionsConfig = field(default_factory=PermissionsConfig)
    hotkeys: HotkeysConfig = field(default_factory=HotkeysConfig)


class ConfigLoader:
    """Loads and manages JARVIS configuration."""

    _instance: Optional['ConfigLoader'] = None
    _config: Optional[JARVISConfig] = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if self._config is None:
            self.load()

    def load(self, config_path: Optional[str] = None) -> JARVISConfig:
        """Load configuration from YAML file."""
        if config_path is None:
            config_path = os.path.join(
                os.path.dirname(__file__), '..', 'config', 'default.yaml'
            )

        config_path = Path(config_path).expanduser().resolve()

        # Load defaults
        config_dict = self._get_defaults()

        # Override with file config if exists
        if config_path.exists():
            with open(config_path, 'r') as f:
                file_config = yaml.safe_load(f) or {}
            config_dict = self._deep_merge(config_dict, file_config)

        # Override with environment variables
        config_dict = self._apply_env_overrides(config_dict)

        # Create typed config object
        self._config = self._dict_to_config(config_dict)
        return self._config

    def _get_defaults(self) -> Dict[str, Any]:
        """Get default configuration as dictionary."""
        return {
            'assistant': {
                'name': 'JARVIS',
                'wake_phrases': ['hey jarvis', 'hello jarvis'],
                'followup_timeout': 15,
                'response_language': 'en'
            },
            'audio': {
                'sample_rate': 16000,
                'channels': 1,
                'chunk_size': 1024,
                'vad_threshold': 0.5,
                'silence_duration': 1.5,
                'wake_word_sensitivity': 0.7,
                'input_device': None,
                'output_device': None,
                'echo_cancellation': True,
                'noise_suppression': True
            },
            'speech_recognition': {
                'engine': 'whisper',
                'model_size': 'base',
                'language': 'en',
                'compute_type': 'float16',
                'device': 'auto'
            },
            'speech_synthesis': {
                'engine': 'kokoro',
                'voice': 'af_heart',
                'speed': 1.0,
                'volume': 0.9
            },
            'llm': {
                'provider': 'ollama',
                'model': 'llama3.2:3b',
                'base_url': 'http://localhost:11434',
                'temperature': 0.3,
                'max_tokens': 2048,
                'timeout': 30,
                'use_for_simple_commands': False
            },
            'browser': {
                'default': 'brave',
                'brave_profile': 'Default',
                'automation_port': 9222,
                'headless': False
            },
            'music': {
                'preferred_service': 'youtube_music',
                'search_limit': 10,
                'fuzzy_match_threshold': 0.75,
                'auto_play_first_result': False,
                'confirm_ambiguous': True
            },
            'mac_control': {
                'require_confirmation_for': ['delete', 'move_to_trash', 'system_shutdown', 'system_restart'],
                'accessibility_check_interval': 5
            },
            'memory': {
                'database_path': '~/Library/Application Support/JARVIS/memory.db',
                'max_conversation_history': 100,
                'max_long_term_memories': 1000,
                'embedding_model': 'sentence-transformers/all-MiniLM-L6-v2'
            },
            'ui': {
                'theme': 'ironman',
                'accent_color': 'cyan',
                'orb_style': 'reactive',
                'animations_enabled': True,
                'window_opacity': 0.95,
                'corner_radius': 16,
                'font_family': 'SF Pro Display, -apple-system, BlinkMacSystemFont, sans-serif',
                'font_size': 14,
                'sidebar_width': 280,
                'right_panel_width': 320
            },
            'security': {
                'keychain_service': 'JARVIS',
                'encrypt_memory': True,
                'log_commands': True,
                'log_level': 'INFO'
            },
            'permissions': {
                'microphone': True,
                'accessibility': True,
                'screen_recording': True,
                'automation': True,
                'full_disk_access': False
            },
            'hotkeys': {
                'toggle_window': 'cmd+shift+j',
                'push_to_talk': 'cmd+shift+space',
                'cancel_command': 'escape'
            }
        }

    def _deep_merge(self, base: Dict, override: Dict) -> Dict:
        """Deep merge two dictionaries."""
        result = base.copy()
        for key, value in override.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = self._deep_merge(result[key], value)
            else:
                result[key] = value
        return result

    def _apply_env_overrides(self, config: Dict) -> Dict:
        """Apply environment variable overrides."""
        env_mappings = {
            'JARVIS_LLM_PROVIDER': ('llm', 'provider'),
            'JARVIS_LLM_MODEL': ('llm', 'model'),
            'JARVIS_LLM_BASE_URL': ('llm', 'base_url'),
            'JARVIS_WAKE_PHRASE': ('assistant', 'wake_phrases'),
            'JARVIS_AUDIO_DEVICE': ('audio', 'input_device'),
            'JARVIS_LOG_LEVEL': ('security', 'log_level'),
            'JARVIS_THEME': ('ui', 'theme'),
        }

        for env_var, (section, key) in env_mappings.items():
            value = os.environ.get(env_var)
            if value is not None:
                if section not in config:
                    config[section] = {}
                # Handle list values
                if key == 'wake_phrases':
                    config[section][key] = [v.strip() for v in value.split(',')]
                elif key in ('input_device', 'automation_port'):
                    config[section][key] = int(value) if value else None
                elif key in ('vad_threshold', 'silence_duration', 'wake_word_sensitivity', 'temperature'):
                    config[section][key] = float(value)
                elif key in ('echo_cancellation', 'noise_suppression', 'use_for_simple_commands'):
                    config[section][key] = value.lower() in ('true', '1', 'yes')
                else:
                    config[section][key] = value

        return config

    def _dict_to_config(self, data: Dict) -> JARVISConfig:
        """Convert dictionary to typed config object."""
        return JARVISConfig(
            assistant=AssistantConfig(**data.get('assistant', {})),
            audio=AudioConfig(**data.get('audio', {})),
            speech_recognition=SpeechRecognitionConfig(**data.get('speech_recognition', {})),
            speech_synthesis=SpeechSynthesisConfig(**data.get('speech_synthesis', {})),
            llm=LLMConfig(**data.get('llm', {})),
            browser=BrowserConfig(**data.get('browser', {})),
            music=MusicConfig(**data.get('music', {})),
            mac_control=MacControlConfig(**data.get('mac_control', {})),
            memory=MemoryConfig(**data.get('memory', {})),
            ui=UIConfig(**data.get('ui', {})),
            security=SecurityConfig(**data.get('security', {})),
            permissions=PermissionsConfig(**data.get('permissions', {})),
            hotkeys=HotkeysConfig(**data.get('hotkeys', {})),
        )

    def get(self) -> JARVISConfig:
        """Get the loaded configuration."""
        if self._config is None:
            self.load()
        return self._config

    def reload(self) -> JARVISConfig:
        """Reload configuration from file."""
        self._config = None
        return self.load()

    def update(self, section: str, key: str, value: Any) -> None:
        """Update a configuration value at runtime."""
        config = self.get()
        section_obj = getattr(config, section, None)
        if section_obj and hasattr(section_obj, key):
            setattr(section_obj, key, value)


def get_config() -> JARVISConfig:
    """Convenience function to get the global config."""
    return ConfigLoader().get()