"""
macOS Controller for JARVIS.
Controls applications, windows, system functions using AppleScript and accessibility APIs.
"""

import asyncio
import subprocess
import shlex
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Any

from application.config_loader import get_config
from application.logging_setup import get_logger

logger = get_logger(__name__)


@dataclass
class ActionResult:
    """Result of a macOS action."""
    success: bool
    message: str = ""
    data: Any = None
    error: str = ""


class MacController:
    """Controls macOS applications and system functions."""

    def __init__(self, config=None):
        self.config = config or get_config()
        self.mac_config = self.config.mac_control
        self._initialized = False
        self._app_bundle_ids = self._load_app_bundle_ids()

    def _load_app_bundle_ids(self) -> Dict[str, str]:
        """Map common app names to bundle identifiers."""
        return {
            'brave': 'com.brave.Browser',
            'chrome': 'com.google.Chrome',
            'safari': 'com.apple.Safari',
            'firefox': 'org.mozilla.firefox',
            'finder': 'com.apple.finder',
            'terminal': 'com.apple.Terminal',
            'iterm': 'com.googlecode.iterm2',
            'vscode': 'com.microsoft.VSCode',
            'code': 'com.microsoft.VSCode',
            'xcode': 'com.apple.dt.Xcode',
            'spotify': 'com.spotify.client',
            'music': 'com.apple.Music',
            'notes': 'com.apple.Notes',
            'textedit': 'com.apple.TextEdit',
            'preview': 'com.apple.Preview',
            'calendar': 'com.apple.iCal',
            'mail': 'com.apple.mail',
            'messages': 'com.apple.iChat',
            'facetime': 'com.apple.FaceTime',
            'photos': 'com.apple.Photos',
            'reminders': 'com.apple.Reminders',
            'maps': 'com.apple.Maps',
            'settings': 'com.apple.systempreferences',
            'system preferences': 'com.apple.systempreferences',
            'activity monitor': 'com.apple.ActivityMonitor',
            'console': 'com.apple.Console',
            'disk utility': 'com.apple.DiskUtility',
            'app store': 'com.apple.AppStore',
            'calculator': 'com.apple.calculator',
            'dictionary': 'com.apple.Dictionary',
            'font book': 'com.apple.FontBook',
            'keychain access': 'com.apple.KeychainAccess',
            'migration assistant': 'com.apple.MigrationAssistant',
            'screen sharing': 'com.apple.ScreenSharing',
            'script editor': 'com.apple.ScriptEditor',
            'terminal': 'com.apple.Terminal',
            'time machine': 'com.apple.TimeMachine',
            'voice memos': 'com.apple.VoiceMemos',
            'books': 'com.apple.iBooksX',
            'podcasts': 'com.apple.podcasts',
            'tv': 'com.apple.TV',
            'home': 'com.apple.Home',
            'shortcuts': 'com.apple.shortcuts',
            'freeform': 'com.apple.Freeform',
            'weather': 'com.apple.Weather',
            'clock': 'com.apple.clock',
            'contacts': 'com.apple.AddressBook',
        }

    async def initialize(self) -> bool:
        """Initialize macOS controller and check permissions."""
        # Check accessibility permissions
        if not await self._check_accessibility_permission():
            logger.warning("Accessibility permission not granted. Some features may not work.")
        
        self._initialized = True
        logger.info("macOS controller initialized")
        return True

    async def _check_accessibility_permission(self) -> bool:
        """Check if accessibility permission is granted."""
        try:
            result = subprocess.run([
                'osascript', '-e',
                'tell application "System Events" to get name of first process'
            ], capture_output=True, text=True, timeout=5)
            return result.returncode == 0
        except Exception:
            return False

    async def _run_applescript(self, script: str, timeout: int = 30) -> ActionResult:
        """Run an AppleScript and return result."""
        try:
            proc = await asyncio.create_subprocess_exec(
                'osascript', '-e', script,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
            
            if proc.returncode == 0:
                return ActionResult(success=True, message=stdout.decode().strip())
            else:
                return ActionResult(success=False, error=stderr.decode().strip())
        except asyncio.TimeoutError:
            return ActionResult(success=False, error="AppleScript timeout")
        except Exception as e:
            return ActionResult(success=False, error=str(e))

    # --- Application Control ---

    async def open_app(self, app_name: str) -> ActionResult:
        """Open an application by name."""
        app_name_lower = app_name.lower().strip()
        bundle_id = self._app_bundle_ids.get(app_name_lower)
        
        if bundle_id:
            script = f'tell application id "{bundle_id}" to activate'
        else:
            # Try by name
            script = f'tell application "{app_name}" to activate'
        
        result = await self._run_applescript(script)
        if result.success:
            result.message = f"Opened {app_name}"
        return result

    async def close_app(self, app_name: str) -> ActionResult:
        """Close an application."""
        app_name_lower = app_name.lower().strip()
        bundle_id = self._app_bundle_ids.get(app_name_lower)
        
        if bundle_id:
            script = f'tell application id "{bundle_id}" to quit'
        else:
            script = f'tell application "{app_name}" to quit'
        
        result = await self._run_applescript(script)
        if result.success:
            result.message = f"Closed {app_name}"
        return result

    async def switch_to_app(self, app_name: str) -> ActionResult:
        """Switch to/focus an application."""
        return await self.open_app(app_name)  # activate brings to front

    async def is_app_running(self, app_name: str) -> bool:
        """Check if an application is running."""
        app_name_lower = app_name.lower().strip()
        bundle_id = self._app_bundle_ids.get(app_name_lower)
        
        if bundle_id:
            script = f'tell application "System Events" to exists (processes where bundle identifier is "{bundle_id}")'
        else:
            script = f'tell application "System Events" to exists (processes where name is "{app_name}")'
        
        result = await self._run_applescript(script)
        return result.success and result.message.lower() == 'true'

    async def get_running_apps(self) -> List[str]:
        """Get list of running applications."""
        script = '''
        tell application "System Events"
            set appList to {}
            repeat with p in (processes where background only is false)
                set end of appList to name of p
            end repeat
            return appList
        end tell
        '''
        result = await self._run_applescript(script)
        if result.success:
            try:
                # Parse AppleScript list format
                apps_str = result.message.strip('{}')
                return [a.strip().strip('"') for a in apps_str.split(',') if a.strip()]
            except Exception:
                return []
        return []

    # --- Window Control ---

    async def minimize_window(self, app_name: str) -> ActionResult:
        """Minimize front window of app."""
        script = f'''
        tell application "System Events"
            tell process "{app_name}"
                set minimized of front window to true
            end tell
        end tell
        '''
        return await self._run_applescript(script)

    async def maximize_window(self, app_name: str) -> ActionResult:
        """Maximize front window of app."""
        script = f'''
        tell application "System Events"
            tell process "{app_name}"
                set zoomed of front window to true
            end tell
        end tell
        '''
        return await self._run_applescript(script)

    async def close_window(self, app_name: str) -> ActionResult:
        """Close front window of app (not quit app)."""
        script = f'''
        tell application "System Events"
            tell process "{app_name}"
                click button 1 of front window
            end tell
        end tell
        '''
        return await self._run_applescript(script)

    # --- Finder & File Operations ---

    async def open_finder(self, path: str = "~") -> ActionResult:
        """Open Finder at specified path."""
        expanded_path = str(Path(path).expanduser().resolve())
        script = f'tell application "Finder" to open POSIX file "{expanded_path}"'
        result = await self._run_applescript(script)
        if result.success:
            result.message = f"Opened Finder at {expanded_path}"
        return result

    async def reveal_in_finder(self, path: str) -> ActionResult:
        """Reveal file/folder in Finder."""
        expanded_path = str(Path(path).expanduser().resolve())
        script = f'tell application "Finder" to reveal POSIX file "{expanded_path}"'
        result = await self._run_applescript(script)
        if result.success:
            await self._run_applescript('tell application "Finder" to activate')
        return result

    async def create_folder(self, path: str, folder_name: str) -> ActionResult:
        """Create a folder at specified path."""
        full_path = Path(path).expanduser().resolve() / folder_name
        try:
            full_path.mkdir(parents=True, exist_ok=True)
            return ActionResult(success=True, message=f"Created folder: {full_path}")
        except Exception as e:
            return ActionResult(success=False, error=str(e))

    async def search_files(self, query: str, location: str = "~") -> ActionResult:
        """Search for files using mdfind (Spotlight)."""
        expanded_location = str(Path(location).expanduser().resolve())
        # Use mdfind for fast Spotlight search
        cmd = ['mdfind', '-onlyin', expanded_location, query]
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await proc.communicate()
            
            if proc.returncode == 0:
                files = stdout.decode().strip().split('\n')
                files = [f for f in files if f]
                return ActionResult(success=True, data=files, message=f"Found {len(files)} files")
            else:
                return ActionResult(success=False, error=stderr.decode())
        except Exception as e:
            return ActionResult(success=False, error=str(e))

    # --- System Control ---

    async def set_volume(self, level: int) -> ActionResult:
        """Set system volume (0-100)."""
        level = max(0, min(100, level))
        script = f'set volume output volume {level}'
        result = await self._run_applescript(script)
        if result.success:
            result.message = f"Volume set to {level}%"
        return result

    async def get_volume(self) -> ActionResult:
        """Get current system volume."""
        script = 'output volume of (get volume settings)'
        result = await self._run_applescript(script)
        if result.success:
            try:
                vol = int(result.message.strip())
                return ActionResult(success=True, data=vol, message=f"Volume: {vol}%")
            except ValueError:
                pass
        return ActionResult(success=False, error="Could not get volume")

    async def set_brightness(self, level: int) -> ActionResult:
        """Set screen brightness (0-100). Note: requires special permissions."""
        # This requires additional tools like 'brightness' CLI
        try:
            # Try using brightness command if available
            proc = await asyncio.create_subprocess_exec(
                'brightness', str(level / 100.0),
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )
            await proc.communicate()
            if proc.returncode == 0:
                return ActionResult(success=True, message=f"Brightness set to {level}%")
        except FileNotFoundError:
            pass
        
        return ActionResult(success=False, error="Brightness control not available (install 'brightness' CLI)")

    async def lock_screen(self) -> ActionResult:
        """Lock the screen."""
        script = '''
        tell application "System Events"
            keystroke "q" using {command down, control down}
        end tell
        '''
        return await self._run_applescript(script)

    async def sleep_system(self) -> ActionResult:
        """Put system to sleep."""
        script = 'tell application "System Events" to sleep'
        return await self._run_applescript(script)

    async def take_screenshot(self, save_path: Optional[str] = None) -> ActionResult:
        """Take a screenshot."""
        if save_path is None:
            save_path = str(Path.home() / 'Desktop' / f'Screenshot_{int(asyncio.get_event_loop().time())}.png')
        
        cmd = ['screencapture', '-x', save_path]
        try:
            proc = await asyncio.create_subprocess_exec(*cmd)
            await proc.communicate()
            if proc.returncode == 0:
                return ActionResult(success=True, message=f"Screenshot saved to {save_path}", data=save_path)
        except Exception as e:
            return ActionResult(success=False, error=str(e))
        return ActionResult(success=False, error="Screenshot failed")

    # --- Keyboard & Mouse Automation ---

    async def type_text(self, text: str) -> ActionResult:
        """Type text at current cursor position."""
        # Escape quotes and special chars for AppleScript
        escaped = text.replace('"', '\\"').replace('\\', '\\\\')
        script = f'tell application "System Events" to keystroke "{escaped}"'
        result = await self._run_applescript(script)
        if result.success:
            result.message = f"Typed: {text[:50]}{'...' if len(text) > 50 else ''}"
        return result

    async def press_key(self, key: str, modifiers: List[str] = None) -> ActionResult:
        """Press a key with optional modifiers."""
        modifiers = modifiers or []
        mod_str = ""
        if modifiers:
            mod_list = ", ".join([f"{m} down" for m in modifiers])
            mod_str = f" using {{{mod_list}}}"
        
        # Map common key names
        key_map = {
            'enter': 'return', 'escape': 'escape', 'tab': 'tab',
            'space': 'space', 'up': 'up arrow', 'down': 'down arrow',
            'left': 'left arrow', 'right': 'right arrow',
            'cmd': 'command', 'ctrl': 'control', 'alt': 'option', 'shift': 'shift'
        }
        key_code = key_map.get(key.lower(), key)
        
        script = f'tell application "System Events" to keystroke "{key_code}"{mod_str}'
        return await self._run_applescript(script)

    async def click_at(self, x: int, y: int) -> ActionResult:
        """Click at screen coordinates."""
        script = f'''
        tell application "System Events"
            click at {{{x}, {y}}}
        end tell
        '''
        return await self._run_applescript(script)

    # --- Shell Command Execution ---

    async def run_shell_command(self, command: str, timeout: int = 30) -> ActionResult:
        """Run a shell command."""
        # Safety: only allow certain commands or require confirmation
        dangerous_patterns = ['rm -rf', 'sudo', 'chmod 777', '>', '>>', '|']
        for pattern in dangerous_patterns:
            if pattern in command:
                return ActionResult(
                    success=False, 
                    error=f"Potentially dangerous command blocked: {pattern}"
                )

        try:
            proc = await asyncio.create_subprocess_shell(
                command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
            
            return ActionResult(
                success=proc.returncode == 0,
                message=stdout.decode().strip() if stdout else "",
                error=stderr.decode().strip() if stderr else "",
                data=proc.returncode
            )
        except asyncio.TimeoutError:
            return ActionResult(success=False, error="Command timeout")
        except Exception as e:
            return ActionResult(success=False, error=str(e))

    # --- Utility ---

    async def get_frontmost_app(self) -> ActionResult:
        """Get name of frontmost application."""
        script = 'tell application "System Events" to get name of first process whose frontmost is true'
        return await self._run_applescript(script)

    async def shutdown(self) -> None:
        """Shutdown controller."""
        self._initialized = False
        logger.info("macOS controller shutdown")