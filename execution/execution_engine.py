"""
Execution Engine for JARVIS.
Orchestrates intent recognition, planning, and subsystem execution.
"""

import asyncio
import time
from dataclasses import dataclass
from typing import Dict, Any, Optional, List

from application.config_loader import get_config
from application.logging_setup import get_logger

logger = get_logger(__name__)


@dataclass
class ExecutionResult:
    """Result of command execution."""
    success: bool
    message: str = ""
    data: Any = None
    error: str = ""
    intent: str = ""
    duration_ms: int = 0


class ExecutionEngine:
    """Main execution engine coordinating all subsystems."""

    def __init__(self, config=None, subsystems: Dict = None):
        self.config = config or get_config()
        self.subsystems = subsystems or {}
        self._initialized = False
        self._command_history: List[ExecutionResult] = []
        self._max_history = 100

    async def initialize(self) -> bool:
        self._initialized = True
        logger.info("Execution engine initialized")
        return True

    async def execute(self, text: str, context: str = "") -> ExecutionResult:
        """Execute a natural language command."""
        start_time = time.time()
        
        # Get intent recognizer
        intent_recognizer = self.subsystems.get('intent')
        if not intent_recognizer:
            return ExecutionResult(
                success=False,
                error="Intent recognizer not available",
                duration_ms=int((time.time() - start_time) * 1000)
            )

        # Recognize intent
        intent = await intent_recognizer.recognize(text, context)
        
        if intent.type.value == 'unknown':
            # Try LLM for complex queries
            llm = self.subsystems.get('llm')
            if llm and not self.config.llm.use_for_simple_commands:
                response = await llm.generate(text, context)
                return ExecutionResult(
                    success=True,
                    message=response.text,
                    intent="llm_conversation",
                    duration_ms=int((time.time() - start_time) * 1000)
                )
            
            return ExecutionResult(
                success=False,
                message="I didn't understand that command.",
                intent="unknown",
                duration_ms=int((time.time() - start_time) * 1000)
            )

        # Check if simple command that doesn't need planner
        simple_intents = {
            'greeting', 'help', 'whats_playing', 'get_system_volume',
            'list_apps', 'show_memory', 'show_settings'
        }
        
        if intent.type.value in simple_intents:
            return await self._execute_simple(intent, text, start_time)

        # Get planner for complex commands
        planner = self.subsystems.get('planner')
        if not planner:
            return ExecutionResult(
                success=False,
                error="Planner not available",
                intent=intent.type.value,
                duration_ms=int((time.time() - start_time) * 1000)
            )

        # Create and execute plan
        intent_data = {
            'intent': intent.type.value,
            'description': intent_recognizer.get_intent_description(intent.type),
            'action': self._intent_to_action(intent.type),
            'parameters': intent.parameters
        }
        
        plan = await planner.create_plan(text, intent_data)
        plan_result = await planner.execute_plan(plan, self.subsystems)
        
        duration_ms = int((time.time() - start_time) * 1000)
        
        # Generate summary message
        message = self._generate_summary(plan, plan_result)
        
        result = ExecutionResult(
            success=plan_result['status'] == 'completed',
            message=message,
            data=plan_result,
            intent=intent.type.value,
            duration_ms=duration_ms
        )

        # Log to history
        self._command_history.append(result)
        if len(self._command_history) > self._max_history:
            self._command_history.pop(0)

        # Log to memory
        memory = self.subsystems.get('memory')
        if memory:
            memory.log_command(text, intent.type.value, result.success, duration_ms, result.error)

        return result

    async def _execute_simple(self, intent, text: str, start_time: float) -> ExecutionResult:
        """Execute simple intents directly."""
        intent_type = intent.type
        params = intent.parameters
        
        try:
            if intent_type.value == 'greeting':
                return ExecutionResult(
                    success=True,
                    message="Hello! How can I help you?",
                    intent='greeting',
                    duration_ms=int((time.time() - start_time) * 1000)
                )
            
            elif intent_type.value == 'help':
                help_text = self._get_help_text()
                return ExecutionResult(
                    success=True,
                    message=help_text,
                    intent='help',
                    duration_ms=int((time.time() - start_time) * 1000)
                )
            
            elif intent_type.value == 'whats_playing':
                music = self.subsystems.get('music')
                if music:
                    state = await music.get_current_status()
                    if state.is_playing:
                        msg = f"Playing: {state.current_title}"
                        if state.current_artist:
                            msg += f" by {state.current_artist}"
                    else:
                        msg = "Nothing is currently playing."
                    return ExecutionResult(
                        success=True,
                        message=msg,
                        intent='whats_playing',
                        duration_ms=int((time.time() - start_time) * 1000)
                    )
                return ExecutionResult(
                    success=False,
                    message="Music controller not available",
                    intent='whats_playing'
                )
            
            elif intent_type.value == 'list_apps':
                mac = self.subsystems.get('mac_control')
                if mac:
                    apps = await mac.get_running_apps()
                    msg = f"Running apps: {', '.join(apps[:10])}"
                    if len(apps) > 10:
                        msg += f" and {len(apps) - 10} more"
                    return ExecutionResult(
                        success=True,
                        message=msg,
                        intent='list_apps',
                        duration_ms=int((time.time() - start_time) * 1000)
                    )
            
            # Add more simple intents as needed
            
        except Exception as e:
            logger.error(f"Simple intent execution error: {e}")
            return ExecutionResult(
                success=False,
                error=str(e),
                intent=intent_type.value,
                duration_ms=int((time.time() - start_time) * 1000)
            )

        return ExecutionResult(
            success=False,
            message=f"Simple intent {intent_type.value} not fully implemented",
            intent=intent_type.value,
            duration_ms=int((time.time() - start_time) * 1000)
        )

    def _intent_to_action(self, intent_type) -> str:
        """Map intent to subsystem action."""
        mapping = {
            'open_app': 'mac_control.open_app',
            'close_app': 'mac_control.close_app',
            'switch_app': 'mac_control.switch_to_app',
            'open_url': 'browser_control.navigate',
            'search_web': 'browser_control.search_web',
            'new_tab': 'browser_control.new_tab',
            'close_tab': 'browser_control.close_tab',
            'switch_tab': 'browser_control.switch_tab',
            'click_element': 'browser_control.click_element',
            'scroll_page': 'browser_control.scroll_page',
            'get_page_content': 'browser_control.get_page_content',
            'play_music': 'music_control.play',
            'play_video': 'music_control.play',
            'pause': 'music_control.pause',
            'resume': 'music_control.resume',
            'next_track': 'music_control.next_track',
            'previous_track': 'music_control.previous_track',
            'set_volume': 'music_control.set_volume',
            'find_files': 'file_manager.find_files',
            'open_finder': 'mac_control.open_finder',
            'create_folder': 'file_manager.create_folder',
            'create_file': 'file_manager.create_file',
            'read_file': 'file_manager.read_file',
            'list_files': 'file_manager.list_directory',
            'copy_file': 'file_manager.copy',
            'move_file': 'file_manager.move',
            'rename_file': 'file_manager.rename',
            'delete_file': 'file_manager.delete',
            'organize_files': 'file_manager.organize_by_type',
            'set_system_volume': 'mac_control.set_volume',
            'lock_screen': 'mac_control.lock_screen',
            'sleep_system': 'mac_control.sleep_system',
            'take_screenshot': 'mac_control.take_screenshot',
            'type_text': 'mac_control.type_text',
            'press_key': 'mac_control.press_key',
        }
        return mapping.get(intent_type.value, '')

    def _generate_summary(self, plan, plan_result: Dict) -> str:
        """Generate human-readable summary of plan execution."""
        completed = plan_result['steps_completed']
        failed = plan_result['steps_failed']
        total = len(plan.steps)
        
        if plan_result['status'] == 'completed':
            return f"Completed {total} step{'s' if total > 1 else ''} successfully."
        elif completed > 0 and failed > 0:
            return f"Partially completed: {completed} succeeded, {failed} failed."
        else:
            return f"Failed to execute: {failed} step{'s' if failed > 1 else ''} failed."

    def _get_help_text(self) -> str:
        """Get help text for available commands."""
        return """I'm JARVIS, your personal AI assistant. Here are some things I can do:

**Applications:**
- "Open Brave" / "Launch Terminal"
- "Close Spotify" / "Quit Safari"
- "Switch to Finder"

**Web Browsing:**
- "Open github.com"
- "Search for Python tutorials"
- "New tab" / "Close tab" / "Switch to tab 2"
- "What's on this page?"

**Music & Video:**
- "Play Bohemian Rhapsody"
- "Play some jazz music"
- "Play a MrBeast video"
- "Pause" / "Resume" / "Next track" / "Previous track"
- "Set volume to 50"
- "What's playing?"

**Files & Folders:**
- "Find PDF files in Documents"
- "Open my Downloads folder"
- "Create a folder called Projects on Desktop"
- "Read the file notes.txt"
- "Organize my Desktop by type"

**System:**
- "Set volume to 30"
- "Lock screen"
- "Take a screenshot"
- "Type 'Hello world'"

**Memory:**
- "Remember that I prefer dark mode"
- "What did I tell you about my preferences?"
- "Show my memory"

Just speak naturally - I'll understand!"""

    def get_history(self, limit: int = 10) -> List[ExecutionResult]:
        """Get recent command history."""
        return self._command_history[-limit:]

    async def shutdown(self) -> None:
        self._initialized = False
        logger.info("Execution engine shutdown")