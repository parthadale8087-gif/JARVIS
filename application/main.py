"""
JARVIS Main Application Entry Point.
Initializes all subsystems and manages the application lifecycle.
"""

import asyncio
import signal
import sys
import threading
from pathlib import Path
from typing import Optional

from application.config_loader import get_config, ConfigLoader
from application.logging_setup import setup_logging, get_logger

logger = get_logger(__name__)


class JARVISApplication:
    """Main JARVIS application class managing all subsystems."""

    def __init__(self):
        self.config = get_config()
        self.logger = setup_logging(self.config.security.log_level)
        self.running = False
        self._shutdown_event = asyncio.Event()
        self._subsystems = {}
        self._main_loop_task: Optional[asyncio.Task] = None
        self._ui_thread: Optional[threading.Thread] = None

    async def initialize(self) -> bool:
        """Initialize all JARVIS subsystems."""
        self.logger.info("=" * 60)
        self.logger.info(f"Initializing {self.config.assistant.name} v1.0.0")
        self.logger.info("=" * 60)

        try:
            # Check macOS permissions
            await self._check_permissions()

            # Initialize core subsystems in order
            await self._init_memory()
            await self._init_voice()
            await self._init_intelligence()
            await self._init_mac_control()
            await self._init_browser_control()
            await self._init_music_control()
            await self._init_file_manager()
            await self._init_intent_engine()
            await self._init_planner()
            await self._init_execution()

            # Initialize UI last (may run in separate thread)
            await self._init_ui()

            self.logger.info("All subsystems initialized successfully")
            return True

        except Exception as e:
            self.logger.exception(f"Failed to initialize JARVIS: {e}")
            await self.shutdown()
            return False

    async def _check_permissions(self) -> None:
        """Check and request required macOS permissions."""
        from security.permissions import PermissionManager
        perm_manager = PermissionManager(self.config)
        results = await perm_manager.check_all()
        
        for perm, granted in results.items():
            status = "GRANTED" if granted else "DENIED"
            self.logger.info(f"Permission {perm}: {status}")
            if not granted and getattr(self.config.permissions, perm, False):
                self.logger.warning(f"Required permission '{perm}' not granted. Some features may not work.")

        self._subsystems['permissions'] = perm_manager

    async def _init_memory(self) -> None:
        """Initialize memory system."""
        from memory.memory_manager import MemoryManager
        memory = MemoryManager(self.config)
        await memory.initialize()
        self._subsystems['memory'] = memory
        self.logger.info("Memory system initialized")

    async def _init_voice(self) -> None:
        """Initialize voice subsystem (wake word, STT, TTS)."""
        from voice.voice_manager import VoiceManager
        voice = VoiceManager(self.config)
        await voice.initialize()
        self._subsystems['voice'] = voice
        self.logger.info("Voice subsystem initialized")

    async def _init_intelligence(self) -> None:
        """Initialize LLM/intelligence subsystem."""
        from intelligence.llm_manager import LLMManager
        llm = LLMManager(self.config)
        await llm.initialize()
        self._subsystems['llm'] = llm
        self.logger.info("Intelligence subsystem initialized")

    async def _init_mac_control(self) -> None:
        """Initialize macOS control subsystem."""
        from mac_control.mac_controller import MacController
        mac = MacController(self.config)
        await mac.initialize()
        self._subsystems['mac_control'] = mac
        self.logger.info("macOS control subsystem initialized")

    async def _init_browser_control(self) -> None:
        """Initialize browser control subsystem."""
        from browser_control.browser_controller import BrowserController
        browser = BrowserController(self.config)
        await browser.initialize()
        self._subsystems['browser'] = browser
        self.logger.info("Browser control subsystem initialized")

    async def _init_music_control(self) -> None:
        """Initialize music control subsystem."""
        from music_control.music_controller import MusicController
        music = MusicController(self.config)
        await music.initialize()
        self._subsystems['music'] = music
        self.logger.info("Music control subsystem initialized")

    async def _init_file_manager(self) -> None:
        """Initialize file manager subsystem."""
        from file_manager.file_manager import FileManager
        files = FileManager(self.config)
        await files.initialize()
        self._subsystems['file_manager'] = files
        self.logger.info("File manager subsystem initialized")

    async def _init_intent_engine(self) -> None:
        """Initialize intent recognition engine."""
        from intent_engine.intent_recognizer import IntentRecognizer
        intent = IntentRecognizer(self.config)
        await intent.initialize()
        self._subsystems['intent'] = intent
        self.logger.info("Intent recognition engine initialized")

    async def _init_planner(self) -> None:
        """Initialize task planner."""
        from planner.task_planner import TaskPlanner
        planner = TaskPlanner(self.config)
        await planner.initialize()
        self._subsystems['planner'] = planner
        self.logger.info("Task planner initialized")

    async def _init_execution(self) -> None:
        """Initialize execution engine."""
        from execution.execution_engine import ExecutionEngine
        execution = ExecutionEngine(self.config, self._subsystems)
        await execution.initialize()
        self._subsystems['execution'] = execution
        self.logger.info("Execution engine initialized")

    async def _init_ui(self) -> None:
        """Initialize UI subsystem."""
        from interface.ui_manager import UIManager
        ui = UIManager(self.config, self._subsystems)
        await ui.initialize()
        self._subsystems['ui'] = ui
        self.logger.info("UI subsystem initialized")

    async def run(self) -> int:
        """Run the main application loop."""
        if not await self.initialize():
            return 1

        self.running = True
        self.logger.info(f"{self.config.assistant.name} is now running. Say '{self.config.assistant.wake_phrases[0]}' to activate.")

        # Set up signal handlers
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, lambda: self._shutdown_event.set())

        try:
            # Start voice listening
            voice = self._subsystems.get('voice')
            if voice:
                await voice.start_listening()

            # Start UI if running in main thread
            ui = self._subsystems.get('ui')
            if ui and hasattr(ui, 'run'):
                # UI runs in main thread (blocking)
                self._main_loop_task = asyncio.create_task(self._main_loop())
                ui.run()  # This blocks until UI closes
            else:
                # Headless mode - just run main loop
                await self._main_loop()

        except Exception as e:
            self.logger.exception(f"Error in main loop: {e}")
            return 1
        finally:
            await self.shutdown()

        return 0

    async def _main_loop(self) -> None:
        """Main application event loop."""
        while self.running and not self._shutdown_event.is_set():
            try:
                await asyncio.wait_for(self._shutdown_event.wait(), timeout=1.0)
            except asyncio.TimeoutError:
                continue  # Check running flag periodically
            except Exception as e:
                self.logger.error(f"Main loop error: {e}")

    def request_shutdown(self) -> None:
        """Request graceful shutdown."""
        self.logger.info("Shutdown requested")
        self.running = False
        self._shutdown_event.set()

    async def shutdown(self) -> None:
        """Gracefully shutdown all subsystems."""
        if not self.running:
            return

        self.logger.info("Shutting down JARVIS...")
        self.running = False
        self._shutdown_event.set()

        # Shutdown in reverse order
        shutdown_order = [
            'ui', 'execution', 'planner', 'intent',
            'file_manager', 'music', 'browser', 'mac_control',
            'llm', 'voice', 'memory', 'permissions'
        ]

        for name in shutdown_order:
            subsystem = self._subsystems.get(name)
            if subsystem and hasattr(subsystem, 'shutdown'):
                try:
                    self.logger.debug(f"Shutting down {name}...")
                    await subsystem.shutdown()
                except Exception as e:
                    self.logger.error(f"Error shutting down {name}: {e}")

        self.logger.info("JARVIS shutdown complete")


def main() -> int:
    """Main entry point."""
    # Ensure we're on macOS
    if sys.platform != 'darwin':
        print("JARVIS requires macOS")
        return 1

    # Create and run application
    app = JARVISApplication()
    
    try:
        return asyncio.run(app.run())
    except KeyboardInterrupt:
        print("\nInterrupted")
        return 130
    except Exception as e:
        print(f"Fatal error: {e}")
        return 1


if __name__ == '__main__':
    sys.exit(main())