"""
Intent Recognizer for JARVIS.
Understands natural language commands and maps them to structured intents.
Uses pattern matching for speed, LLM for complex queries.
"""

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Tuple
from enum import Enum

from application.config_loader import get_config
from application.logging_setup import get_logger

logger = get_logger(__name__)


class IntentType(Enum):
    """Types of intents JARVIS can handle."""
    # Application control
    OPEN_APP = "open_app"
    CLOSE_APP = "close_app"
    SWITCH_APP = "switch_app"
    LIST_APPS = "list_apps"
    
    # Browser control
    OPEN_URL = "open_url"
    SEARCH_WEB = "search_web"
    NEW_TAB = "new_tab"
    CLOSE_TAB = "close_tab"
    SWITCH_TAB = "switch_tab"
    CLICK_ELEMENT = "click_element"
    FILL_FORM = "fill_form"
    SCROLL_PAGE = "scroll_page"
    GET_PAGE_CONTENT = "get_page_content"
    
    # Music/Video
    PLAY_MUSIC = "play_music"
    PLAY_VIDEO = "play_video"
    PAUSE = "pause"
    RESUME = "resume"
    NEXT_TRACK = "next_track"
    PREVIOUS_TRACK = "previous_track"
    SET_VOLUME = "set_volume"
    WHATS_PLAYING = "whats_playing"
    
    # File operations
    FIND_FILES = "find_files"
    OPEN_FINDER = "open_finder"
    CREATE_FOLDER = "create_folder"
    CREATE_FILE = "create_file"
    READ_FILE = "read_file"
    LIST_FILES = "list_files"
    COPY_FILE = "copy_file"
    MOVE_FILE = "move_file"
    RENAME_FILE = "rename_file"
    DELETE_FILE = "delete_file"
    ORGANIZE_FILES = "organize_files"
    
    # System control
    SET_SYSTEM_VOLUME = "set_system_volume"
    GET_SYSTEM_VOLUME = "get_system_volume"
    LOCK_SCREEN = "lock_screen"
    SLEEP_SYSTEM = "sleep_system"
    TAKE_SCREENSHOT = "take_screenshot"
    TYPE_TEXT = "type_text"
    PRESS_KEY = "press_key"
    
    # Memory/Preferences
    REMEMBER = "remember"
    RECALL = "recall"
    FORGET = "forget"
    SHOW_MEMORY = "show_memory"
    
    # Settings
    CHANGE_SETTING = "change_setting"
    SHOW_SETTINGS = "show_settings"
    
    # Conversation
    GREETING = "greeting"
    HELP = "help"
    UNKNOWN = "unknown"


@dataclass
class Intent:
    """Recognized intent with parameters."""
    type: IntentType
    confidence: float
    parameters: Dict[str, Any] = field(default_factory=dict)
    original_text: str = ""
    requires_confirmation: bool = False


class IntentRecognizer:
    """Recognizes intents from natural language."""

    def __init__(self, config=None):
        self.config = config or get_config()
        self._patterns = self._build_patterns()
        self._llm = None
        self._initialized = False

    def _build_patterns(self) -> Dict[IntentType, List[Tuple[re.Pattern, Dict]]]:
        """Build regex patterns for intent matching."""
        patterns = {}
        
        # App control
        patterns[IntentType.OPEN_APP] = [
            (re.compile(r'^(?:open|launch|start|run)\s+(?!my\s+(?:\w+\s+)?(?:folder|directory))(.+)$', re.I), {'app_name': 1}),
            (re.compile(r'^(?:can you )?open\s+(?!my\s+(?:\w+\s+)?(?:folder|directory))(.+)$', re.I), {'app_name': 1}),
        ]
        
        patterns[IntentType.CLOSE_APP] = [
            (re.compile(r'^(?:close|quit|exit|stop)\s+(.+)$', re.I), {'app_name': 1}),
        ]
        
        patterns[IntentType.SWITCH_APP] = [
            (re.compile(r'^(?:switch to|go to|focus)\s+(.+)$', re.I), {'app_name': 1}),
        ]
        
        patterns[IntentType.LIST_APPS] = [
            (re.compile(r'^(?:what|which)\s+(?:apps?|applications?)\s+(?:are\s+)?(?:running|open)', re.I), {}),
            (re.compile(r'^list\s+(?:running\s+)?apps?', re.I), {}),
        ]
        
        # Browser
        patterns[IntentType.OPEN_URL] = [
            (re.compile(r'^(?:open|go to|navigate to|visit)\s+(https?://\S+)', re.I), {'url': 1}),
            (re.compile(r'^(?:open|go to)\s+([\w.-]+\.\w+)', re.I), {'url': 1}),
        ]
        
        patterns[IntentType.SEARCH_WEB] = [
            (re.compile(r'^(?:search|google|look up)\s+(?:for\s+)?(.+)$', re.I), {'query': 1}),
            (re.compile(r'^(?:search\s+(?:the\s+)?web\s+for\s+)(.+)$', re.I), {'query': 1}),
        ]
        
        patterns[IntentType.NEW_TAB] = [
            (re.compile(r'^(?:new\s+tab|open\s+(?:a\s+)?new\s+tab)', re.I), {}),
        ]
        
        patterns[IntentType.CLOSE_TAB] = [
            (re.compile(r'^(?:close\s+(?:this\s+)?tab)', re.I), {}),
        ]
        
        patterns[IntentType.SWITCH_TAB] = [
            (re.compile(r'^(?:switch\s+(?:to\s+)?tab\s+(\d+))', re.I), {'tab_index': 1}),
            (re.compile(r'^(?:go\s+(?:to\s+)?tab\s+(\d+))', re.I), {'tab_index': 1}),
        ]
        
        patterns[IntentType.CLICK_ELEMENT] = [
            (re.compile(r'^(?:click|press)\s+(.+)$', re.I), {'selector': 1}),
        ]
        
        patterns[IntentType.SCROLL_PAGE] = [
            (re.compile(r'^(?:scroll\s+(?:up|down))', re.I), {'direction': 1}),
            (re.compile(r'^(?:scroll\s+(?:up|down)\s+by\s+(\d+))', re.I), {'direction': 1, 'amount': 2}),
        ]
        
        patterns[IntentType.GET_PAGE_CONTENT] = [
            (re.compile(r'^(?:what(?:\'s| is)\s+on\s+(?:this\s+)?page|read\s+(?:this\s+)?page|summarize\s+(?:this\s+)?page)', re.I), {}),
        ]
        
        # Music/Video - PLAY_VIDEO first (more specific) then PLAY_MUSIC
        patterns[IntentType.PLAY_VIDEO] = [
            (re.compile(r'^(?:play|watch)\s+(?:.+\s+)?video\s+(.+)$', re.I), {'query': 1}),
            (re.compile(r'^(?:play|watch)\s+(.+?)\s+video$', re.I), {'query': 1}),
            (re.compile(r'^(?:open\s+(?:youtube|yt)\s+(?:and\s+)?(?:play|watch)\s+)(.+)$', re.I), {'query': 1}),
        ]
        
        patterns[IntentType.PLAY_MUSIC] = [
            (re.compile(r'^(?:play|put on)\s+(?:music\s+)?(.+)$', re.I), {'query': 1}),
            (re.compile(r'^(?:play\s+(?:song|track)\s+)(.+)$', re.I), {'query': 1}),
        ]
        
        patterns[IntentType.PAUSE] = [
            (re.compile(r'^(?:pause|stop\s+(?:the\s+)?(?:music|video|playback))', re.I), {}),
        ]
        
        patterns[IntentType.RESUME] = [
            (re.compile(r'^(?:resume|continue|play\s+(?:again|on))', re.I), {}),
        ]
        
        patterns[IntentType.NEXT_TRACK] = [
            (re.compile(r'^(?:next|skip|next\s+(?:song|track|video))', re.I), {}),
        ]
        
        patterns[IntentType.PREVIOUS_TRACK] = [
            (re.compile(r'^(?:previous|prev|back|previous\s+(?:song|track|video))', re.I), {}),
        ]
        
        patterns[IntentType.SET_VOLUME] = [
            (re.compile(r'^(?:set\s+volume\s+(?:to\s+)?(\d+))', re.I), {'level': 1}),
            (re.compile(r'^volume\s+(\d+)', re.I), {'level': 1}),
        ]
        
        patterns[IntentType.WHATS_PLAYING] = [
            (re.compile(r'^(?:what(?:\'s| is)\s+playing|now\s+playing|current\s+(?:song|track|video))', re.I), {}),
        ]
        
        # File operations
        patterns[IntentType.FIND_FILES] = [
            (re.compile(r'^(?:find|search for|locate)\s+(?:file\s+)?(.+)$', re.I), {'query': 1}),
            (re.compile(r'^(?:where\s+is\s+)(.+)$', re.I), {'query': 1}),
        ]
        
        patterns[IntentType.OPEN_FINDER] = [
            (re.compile(r'^(?:open\s+(?:the\s+)?(?:folder|directory|finder)(?:\s+(.+))?)', re.I), {'path': 1}),
            (re.compile(r'^(?:open\s+my\s+(\w+\s+)?(?:folder|directory)(?:\s+(.+))?)', re.I), {'path': 2}),
        ]
        
        patterns[IntentType.CREATE_FOLDER] = [
            (re.compile(r'^(?:create|make|new)\s+(?:a\s+)?folder\s+(?:named\s+|called\s+)?(.+)$', re.I), {'name': 1}),
            (re.compile(r'^(?:mkdir\s+)(.+)$', re.I), {'name': 1}),
        ]
        
        patterns[IntentType.CREATE_FILE] = [
            (re.compile(r'^(?:create|make|new)\s+(?:a\s+)?file\s+(?:named\s+|called\s+)?(.+)$', re.I), {'name': 1}),
            (re.compile(r'^(?:touch\s+)(.+)$', re.I), {'name': 1}),
        ]
        
        patterns[IntentType.READ_FILE] = [
            (re.compile(r'^(?:read|show|cat|display)\s+(?:the\s+)?file\s+(.+)$', re.I), {'path': 1}),
            (re.compile(r'^(?:what(?:\'s| is)\s+in\s+)(.+)$', re.I), {'path': 1}),
        ]
        
        patterns[IntentType.LIST_FILES] = [
            (re.compile(r'^(?:list|show)\s+(?:files?|contents?)\s+(?:in\s+)?(.+)?$', re.I), {'path': 1}),
        ]
        
        patterns[IntentType.COPY_FILE] = [
            (re.compile(r'^(?:copy\s+)(.+?)\s+(?:to|into)\s+(.+)$', re.I), {'source': 1, 'destination': 2}),
        ]
        
        patterns[IntentType.MOVE_FILE] = [
            (re.compile(r'^(?:move\s+)(.+?)\s+(?:to|into)\s+(.+)$', re.I), {'source': 1, 'destination': 2}),
        ]
        
        patterns[IntentType.RENAME_FILE] = [
            (re.compile(r'^(?:rename\s+)(.+?)\s+(?:to|as)\s+(.+)$', re.I), {'source': 1, 'new_name': 2}),
        ]
        
        patterns[IntentType.DELETE_FILE] = [
            (re.compile(r'^(?:delete|remove|trash)\s+(.+)$', re.I), {'path': 1}),
        ]
        
        patterns[IntentType.ORGANIZE_FILES] = [
            (re.compile(r'^(?:organize|sort)\s+(?:files?\s+)?(?:in\s+)?(.+?)(?:\s+by\s+(type|date|name))?$', re.I), {'path': 1, 'method': 2}),
        ]
        
        # System
        patterns[IntentType.SET_SYSTEM_VOLUME] = [
            (re.compile(r'^(?:set\s+(?:system\s+)?volume\s+(?:to\s+)?(\d+))', re.I), {'level': 1}),
            (re.compile(r'^(?:volume\s+(?:up|down)\s+(\d+)?)', re.I), {'direction': 1, 'amount': 2}),
        ]
        
        patterns[IntentType.LOCK_SCREEN] = [
            (re.compile(r'^(?:lock\s+(?:screen|computer|mac))', re.I), {}),
        ]
        
        patterns[IntentType.SLEEP_SYSTEM] = [
            (re.compile(r'^(?:sleep|put\s+(?:to\s+)?sleep)', re.I), {}),
        ]
        
        patterns[IntentType.TAKE_SCREENSHOT] = [
            (re.compile(r'^(?:take\s+(?:a\s+)?screenshot|capture\s+(?:the\s+)?screen)', re.I), {}),
        ]
        
        patterns[IntentType.TYPE_TEXT] = [
            (re.compile(r'^(?:type\s+)(.+)$', re.I), {'text': 1}),
        ]
        
        patterns[IntentType.PRESS_KEY] = [
            (re.compile(r'^(?:press\s+(?:the\s+)?)(.+)$', re.I), {'key': 1}),
        ]
        
        # Memory
        patterns[IntentType.REMEMBER] = [
            (re.compile(r'^(?:remember|note\s+down)\s+(?:that\s+)?(.+)$', re.I), {'content': 1}),
        ]
        
        patterns[IntentType.RECALL] = [
            (re.compile(r'^(?:what\s+(?:did\s+)?(?:i\s+)?(?:tell\s+you|said)|recall)\s+(.+)$', re.I), {'query': 1}),
        ]
        
        patterns[IntentType.SHOW_MEMORY] = [
            (re.compile(r'^(?:show\s+(?:me\s+)?(?:my\s+)?(?:memory|notes|preferences))', re.I), {}),
        ]
        
        # Settings
        patterns[IntentType.CHANGE_SETTING] = [
            (re.compile(r'^(?:change|set|update)\s+(?:setting\s+)?(.+?)\s+to\s+(.+)$', re.I), {'setting': 1, 'value': 2}),
        ]
        
        patterns[IntentType.SHOW_SETTINGS] = [
            (re.compile(r'^(?:show\s+(?:me\s+)?settings|settings)', re.I), {}),
        ]
        
        # Conversation
        patterns[IntentType.GREETING] = [
            (re.compile(r'^(?:hi|hello|hey|good\s+(?:morning|afternoon|evening))', re.I), {}),
        ]
        
        patterns[IntentType.HELP] = [
            (re.compile(r'^(?:help|what\s+can\s+you\s+do|commands)', re.I), {}),
        ]
        
        return patterns

    def set_llm(self, llm) -> None:
        """Set LLM for complex intent recognition."""
        self._llm = llm

    async def initialize(self) -> bool:
        """Initialize intent recognizer."""
        self._initialized = True
        logger.info("Intent recognizer initialized")
        return True

    async def recognize(self, text: str, context: str = "") -> Intent:
        """Recognize intent from text."""
        text = text.strip()
        
        if not text:
            return Intent(type=IntentType.UNKNOWN, confidence=0.0, original_text=text)

        # Try pattern matching first (fast)
        intent = self._match_patterns(text)
        if intent and intent.confidence > 0.7:
            return intent

        # If low confidence and LLM available, use LLM
        if self._llm and intent and intent.confidence < 0.7:
            llm_intent = await self._recognize_with_llm(text, context)
            if llm_intent.confidence > intent.confidence:
                return llm_intent

        return intent or Intent(
            type=IntentType.UNKNOWN,
            confidence=0.0,
            original_text=text
        )

    def _match_patterns(self, text: str) -> Optional[Intent]:
        """Match text against regex patterns."""
        best_intent = None
        best_confidence = 0.0

        for intent_type, pattern_list in self._patterns.items():
            for pattern, param_map in pattern_list:
                match = pattern.match(text)
                if match:
                    # Extract parameters
                    params = {}
                    for param_name, group_index in param_map.items():
                        if isinstance(group_index, int):
                            value = match.group(group_index)
                            if value:
                                params[param_name] = value.strip()
                    
                    # Calculate confidence based on pattern specificity
                    confidence = 0.85  # Base confidence for pattern match
                    
                    if confidence > best_confidence:
                        best_confidence = confidence
                        best_intent = Intent(
                            type=intent_type,
                            confidence=confidence,
                            parameters=params,
                            original_text=text,
                            requires_confirmation=intent_type in [
                                IntentType.DELETE_FILE, IntentType.MOVE_FILE
                            ]
                        )

        return best_intent

    async def _recognize_with_llm(self, text: str, context: str) -> Intent:
        """Use LLM for intent recognition."""
        if not self._llm:
            return Intent(type=IntentType.UNKNOWN, confidence=0.0, original_text=text)

        prompt = f"""Analyze this command and identify the intent. Return JSON only.

Available intents: {[i.value for i in IntentType]}

Context: {context}
Command: "{text}"

Return: {{"intent": "intent_type", "confidence": 0.0-1.0, "parameters": {{}}, "requires_confirmation": false}}"""

        try:
            response = await self._llm.quick_response(prompt, max_tokens=200)
            import json
            data = json.loads(response)
            
            intent_type = IntentType(data.get('intent', 'unknown'))
            return Intent(
                type=intent_type,
                confidence=data.get('confidence', 0.5),
                parameters=data.get('parameters', {}),
                original_text=text,
                requires_confirmation=data.get('requires_confirmation', False)
            )
        except Exception as e:
            logger.debug(f"LLM intent recognition failed: {e}")
            return Intent(type=IntentType.UNKNOWN, confidence=0.0, original_text=text)

    def get_intent_description(self, intent_type: IntentType) -> str:
        """Get human-readable description of intent."""
        descriptions = {
            IntentType.OPEN_APP: "Open an application",
            IntentType.CLOSE_APP: "Close an application",
            IntentType.SWITCH_APP: "Switch to an application",
            IntentType.LIST_APPS: "List running applications",
            IntentType.OPEN_URL: "Open a website",
            IntentType.SEARCH_WEB: "Search the web",
            IntentType.NEW_TAB: "Open new browser tab",
            IntentType.CLOSE_TAB: "Close browser tab",
            IntentType.SWITCH_TAB: "Switch browser tab",
            IntentType.CLICK_ELEMENT: "Click element on page",
            IntentType.FILL_FORM: "Fill form field",
            IntentType.SCROLL_PAGE: "Scroll page",
            IntentType.GET_PAGE_CONTENT: "Get page content",
            IntentType.PLAY_MUSIC: "Play music",
            IntentType.PLAY_VIDEO: "Play video",
            IntentType.PAUSE: "Pause playback",
            IntentType.RESUME: "Resume playback",
            IntentType.NEXT_TRACK: "Next track",
            IntentType.PREVIOUS_TRACK: "Previous track",
            IntentType.SET_VOLUME: "Set playback volume",
            IntentType.WHATS_PLAYING: "Check what's playing",
            IntentType.FIND_FILES: "Find files",
            IntentType.OPEN_FINDER: "Open Finder",
            IntentType.CREATE_FOLDER: "Create folder",
            IntentType.CREATE_FILE: "Create file",
            IntentType.READ_FILE: "Read file",
            IntentType.LIST_FILES: "List files",
            IntentType.COPY_FILE: "Copy file",
            IntentType.MOVE_FILE: "Move file",
            IntentType.RENAME_FILE: "Rename file",
            IntentType.DELETE_FILE: "Delete file",
            IntentType.ORGANIZE_FILES: "Organize files",
            IntentType.SET_SYSTEM_VOLUME: "Set system volume",
            IntentType.LOCK_SCREEN: "Lock screen",
            IntentType.SLEEP_SYSTEM: "Sleep system",
            IntentType.TAKE_SCREENSHOT: "Take screenshot",
            IntentType.TYPE_TEXT: "Type text",
            IntentType.PRESS_KEY: "Press key",
            IntentType.REMEMBER: "Remember something",
            IntentType.RECALL: "Recall memory",
            IntentType.SHOW_MEMORY: "Show memory",
            IntentType.CHANGE_SETTING: "Change setting",
            IntentType.SHOW_SETTINGS: "Show settings",
            IntentType.GREETING: "Greeting",
            IntentType.HELP: "Help",
        }
        return descriptions.get(intent_type, "Unknown command")

    async def shutdown(self) -> None:
        """Shutdown intent recognizer."""
        self._initialized = False