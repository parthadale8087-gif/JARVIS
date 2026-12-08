"""
Browser Controller for JARVIS.
Controls Brave Browser using Chrome DevTools Protocol (CDP).
Supports tabs, navigation, clicking, form filling, and content extraction.
"""

import asyncio
import json
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Set
from pathlib import Path

from application.config_loader import get_config
from application.logging_setup import get_logger

logger = get_logger(__name__)


@dataclass
class TabInfo:
    """Information about a browser tab."""
    id: str
    url: str
    title: str
    favicon_url: str = ""
    is_active: bool = False
    is_loading: bool = False


@dataclass
class BrowserActionResult:
    """Result of a browser action."""
    success: bool
    message: str = ""
    data: Any = None
    error: str = ""


class BrowserController:
    """Controls Brave Browser via CDP."""

    def __init__(self, config=None):
        self.config = config or get_config()
        self.browser_config = self.config.browser
        self._cdp_client = None
        self._websocket = None
        self._tabs: Dict[str, TabInfo] = {}
        self._active_tab_id: Optional[str] = None
        self._message_id = 0
        self._pending_requests: Dict[int, asyncio.Future] = {}
        self._initialized = False
        self._event_listeners: Dict[str, List[callable]] = {}

    async def initialize(self) -> bool:
        """Initialize browser connection."""
        try:
            # Start Brave with remote debugging if not running
            await self._ensure_brave_running()
            
            # Connect to CDP
            await self._connect_cdp()
            
            # Get initial tabs
            await self._refresh_tabs()
            
            self._initialized = True
            logger.info("Browser controller initialized")
            return True
        except Exception as e:
            logger.error(f"Browser controller initialization failed: {e}")
            return False

    async def _ensure_brave_running(self) -> None:
        """Ensure Brave is running with remote debugging enabled."""
        import subprocess
        
        # Check if Brave is already running with debug port
        try:
            import aiohttp
            async with aiohttp.ClientSession() as session:
                async with session.get(f"http://localhost:{self.browser_config.automation_port}/json/version") as resp:
                    if resp.status == 200:
                        logger.debug("Brave already running with CDP")
                        return
        except Exception:
            pass

        # Launch Brave with remote debugging
        brave_paths = [
            "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
            "/Applications/Brave Browser Beta.app/Contents/MacOS/Brave Browser Beta",
            "/Applications/Brave Browser Nightly.app/Contents/MacOS/Brave Browser Nightly",
        ]

        brave_path = None
        for path in brave_paths:
            if Path(path).exists():
                brave_path = path
                break

        if not brave_path:
            # Try using 'open' command
            brave_path = "open -a 'Brave Browser'"

        # Build launch command
        if brave_path.startswith("open"):
            cmd = [
                "open", "-a", "Brave Browser", "--args",
                f"--remote-debugging-port={self.browser_config.automation_port}",
                f"--user-data-dir={Path.home() / 'Library' / 'Application Support' / 'BraveSoftware' / 'Brave-Browser' / self.browser_config.brave_profile}"
            ]
        else:
            cmd = [
                brave_path,
                f"--remote-debugging-port={self.browser_config.automation_port}",
                f"--user-data-dir={Path.home() / 'Library' / 'Application Support' / 'BraveSoftware' / 'Brave-Browser' / self.browser_config.brave_profile}"
            ]

        if self.browser_config.headless:
            cmd.append("--headless")

        logger.info(f"Launching Brave with CDP on port {self.browser_config.automation_port}")
        
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL
        )
        
        # Wait for Brave to start
        for _ in range(30):
            await asyncio.sleep(0.5)
            try:
                import aiohttp
                async with aiohttp.ClientSession() as session:
                    async with session.get(f"http://localhost:{self.browser_config.automation_port}/json/version") as resp:
                        if resp.status == 200:
                            logger.info("Brave launched successfully with CDP")
                            return
            except Exception:
                continue
        
        raise RuntimeError("Brave failed to start with CDP")

    async def _connect_cdp(self) -> None:
        """Connect to Chrome DevTools Protocol via WebSocket."""
        import aiohttp
        
        # Get WebSocket debugger URL
        async with aiohttp.ClientSession() as session:
            async with session.get(f"http://localhost:{self.browser_config.automation_port}/json/version") as resp:
                version_info = await resp.json()
                ws_url = version_info.get('webSocketDebuggerUrl')
        
        if not ws_url:
            raise RuntimeError("Could not get CDP WebSocket URL")

        # Connect WebSocket
        self._websocket = await aiohttp.ClientSession().ws_connect(ws_url)
        
        # Start message listener
        asyncio.create_task(self._listen_messages())
        
        # Enable domains
        await self._send_command("Target.setAutoAttach", {"autoAttach": True, "waitForDebuggerOnStart": False, "flatten": True}, timeout=60)
        await self._send_command("Target.setDiscoverTargets", {"discover": True}, timeout=60)

    async def _listen_messages(self) -> None:
        """Listen for CDP messages."""
        try:
            async for msg in self._websocket:
                if msg.type.name == 'TEXT':
                    data = json.loads(msg.data)
                    await self._handle_message(data)
                elif msg.type.name in ('CLOSE', 'CLOSING', 'CLOSED'):
                    logger.warning("CDP WebSocket closed")
                    break
        except Exception as e:
            logger.error(f"CDP listener error: {e}")

    async def _handle_message(self, data: Dict) -> None:
        """Handle incoming CDP message."""
        msg_id = data.get('id')
        method = data.get('method')
        params = data.get('params', {})

        # Handle response to our command
        if msg_id in self._pending_requests:
            future = self._pending_requests.pop(msg_id)
            if 'error' in data:
                future.set_exception(Exception(data['error'].get('message', 'Unknown error')))
            else:
                future.set_result(data.get('result', {}))
            return

        # Handle events
        if method:
            # Target events
            if method == 'Target.targetCreated':
                target_info = params.get('targetInfo', {})
                if target_info.get('type') == 'page':
                    await self._attach_to_target(target_info['targetId'])
            elif method == 'Target.targetDestroyed':
                target_id = params.get('targetId')
                self._tabs.pop(target_id, None)
            elif method == 'Target.targetInfoChanged':
                target_info = params.get('targetInfo', {})
                if target_info.get('targetId') in self._tabs:
                    tab = self._tabs[target_info['targetId']]
                    tab.url = target_info.get('url', tab.url)
                    tab.title = target_info.get('title', tab.title)
            
            # Page events
            elif method == 'Page.loadEventFired':
                await self._refresh_tabs()
            
            # Emit to listeners
            for listener in self._event_listeners.get(method, []):
                try:
                    listener(params)
                except Exception as e:
                    logger.error(f"Event listener error: {e}")

    async def _send_command(self, method: str, params: Dict = None, timeout: int = 60) -> Dict:
        """Send CDP command and wait for response."""
        if not self._websocket:
            raise RuntimeError("Not connected to CDP")

        self._message_id += 1
        msg_id = self._message_id
        
        message = {
            "id": msg_id,
            "method": method,
            "params": params or {}
        }

        future = asyncio.get_event_loop().create_future()
        self._pending_requests[msg_id] = future

        await self._websocket.send_json(message)

        try:
            result = await asyncio.wait_for(future, timeout=timeout)
            return result
        except asyncio.TimeoutError:
            self._pending_requests.pop(msg_id, None)
            raise RuntimeError(f"CDP command timeout: {method}")

    async def _attach_to_target(self, target_id: str) -> None:
        """Attach to a target for debugging."""
        result = await self._send_command("Target.attachToTarget", {
            "targetId": target_id,
            "flatten": True
        })
        session_id = result.get('sessionId')
        
        if session_id:
            # Enable page domain for this session
            await self._send_command("Page.enable", {}, session_id=session_id)
            
            # Get tab info
            target_info = await self._send_command("Target.getTargetInfo", {"targetId": target_id})
            info = target_info.get('targetInfo', {})
            
            self._tabs[target_id] = TabInfo(
                id=target_id,
                url=info.get('url', ''),
                title=info.get('title', ''),
                is_active=info.get('attached', False)
            )

    async def _refresh_tabs(self) -> None:
        """Refresh tab list from browser."""
        result = await self._send_command("Target.getTargets")
        targets = result.get('targetInfos', [])
        
        new_tabs = {}
        for target in targets:
            if target.get('type') == 'page':
                tid = target['targetId']
                if tid in self._tabs:
                    tab = self._tabs[tid]
                    tab.url = target.get('url', tab.url)
                    tab.title = target.get('title', tab.title)
                    tab.is_active = target.get('attached', False)
                else:
                    tab = TabInfo(
                        id=tid,
                        url=target.get('url', ''),
                        title=target.get('title', ''),
                        is_active=target.get('attached', False)
                    )
                new_tabs[tid] = tab
                
                if tab.is_active:
                    self._active_tab_id = tid
        
        self._tabs = new_tabs

    # --- Public API ---

    async def navigate(self, url: str, tab_id: Optional[str] = None) -> BrowserActionResult:
        """Navigate to a URL."""
        if not url.startswith(('http://', 'https://', 'file://')):
            url = 'https://' + url
        
        tab_id = tab_id or self._active_tab_id
        if not tab_id:
            return BrowserActionResult(success=False, error="No active tab")

        try:
            # Find session ID for tab
            targets = await self._send_command("Target.getTargets")
            session_id = None
            for t in targets.get('targetInfos', []):
                if t['targetId'] == tab_id and 'sessionId' in t:
                    session_id = t['sessionId']
                    break

            if not session_id:
                attach_result = await self._send_command("Target.attachToTarget", {
                    "targetId": tab_id, "flatten": True
                })
                session_id = attach_result.get('sessionId')

            if session_id:
                await self._send_command("Page.navigate", {"url": url}, session_id=session_id)
                
                # Wait for navigation
                await asyncio.sleep(1)
                await self._refresh_tabs()
                
                tab = self._tabs.get(tab_id)
                return BrowserActionResult(
                    success=True, 
                    message=f"Navigated to {url}",
                    data={"url": tab.url if tab else url, "title": tab.title if tab else ""}
                )
        except Exception as e:
            return BrowserActionResult(success=False, error=str(e))

    async def new_tab(self, url: str = "https://www.google.com") -> BrowserActionResult:
        """Open a new tab."""
        try:
            result = await self._send_command("Target.createTarget", {"url": url})
            target_id = result.get('targetId')
            
            if target_id:
                await asyncio.sleep(0.5)
                await self._refresh_tabs()
                tab = self._tabs.get(target_id)
                return BrowserActionResult(
                    success=True,
                    message=f"Opened new tab",
                    data={"tab_id": target_id, "url": tab.url if tab else url}
                )
        except Exception as e:
            return BrowserActionResult(success=False, error=str(e))

    async def close_tab(self, tab_id: Optional[str] = None) -> BrowserActionResult:
        """Close a tab."""
        tab_id = tab_id or self._active_tab_id
        if not tab_id:
            return BrowserActionResult(success=False, error="No tab to close")

        try:
            await self._send_command("Target.closeTarget", {"targetId": tab_id})
            self._tabs.pop(tab_id, None)
            await self._refresh_tabs()
            return BrowserActionResult(success=True, message="Tab closed")
        except Exception as e:
            return BrowserActionResult(success=False, error=str(e))

    async def switch_tab(self, tab_id: str) -> BrowserActionResult:
        """Switch to a tab."""
        if tab_id not in self._tabs:
            return BrowserActionResult(success=False, error="Tab not found")

        try:
            await self._send_command("Target.activateTarget", {"targetId": tab_id})
            await self._send_command("Target.bringToFront", {"targetId": tab_id})
            self._active_tab_id = tab_id
            await self._refresh_tabs()
            tab = self._tabs.get(tab_id)
            return BrowserActionResult(
                success=True,
                message=f"Switched to tab: {tab.title if tab else tab_id}",
                data={"tab_id": tab_id, "url": tab.url if tab else "", "title": tab.title if tab else ""}
            )
        except Exception as e:
            return BrowserActionResult(success=False, error=str(e))

    async def get_tabs(self) -> List[TabInfo]:
        """Get list of all tabs."""
        await self._refresh_tabs()
        return list(self._tabs.values())

    async def get_active_tab(self) -> Optional[TabInfo]:
        """Get active tab info."""
        if self._active_tab_id:
            return self._tabs.get(self._active_tab_id)
        return None

    async def search_web(self, query: str, engine: str = "google") -> BrowserActionResult:
        """Search the web."""
        search_urls = {
            'google': f"https://www.google.com/search?q={query.replace(' ', '+')}",
            'duckduckgo': f"https://duckduckgo.com/?q={query.replace(' ', '+')}",
            'bing': f"https://www.bing.com/search?q={query.replace(' ', '+')}",
        }
        url = search_urls.get(engine.lower(), search_urls['google'])
        return await self.navigate(url)

    async def get_page_content(self, tab_id: Optional[str] = None) -> BrowserActionResult:
        """Get page content (text) from a tab."""
        tab_id = tab_id or self._active_tab_id
        if not tab_id:
            return BrowserActionResult(success=False, error="No active tab")

        try:
            # Find session ID
            targets = await self._send_command("Target.getTargets")
            session_id = None
            for t in targets.get('targetInfos', []):
                if t['targetId'] == tab_id and 'sessionId' in t:
                    session_id = t['sessionId']
                    break

            if not session_id:
                attach_result = await self._send_command("Target.attachToTarget", {
                    "targetId": tab_id, "flatten": True
                })
                session_id = attach_result.get('sessionId')

            if session_id:
                # Get document content
                result = await self._send_command("Runtime.evaluate", {
                    "expression": "document.body.innerText",
                    "returnByValue": True
                }, session_id=session_id)

                content = result.get('result', {}).get('value', '')
                return BrowserActionResult(
                    success=True,
                    message="Page content retrieved",
                    data={"content": content[:50000]}  # Limit size
                )
        except Exception as e:
            return BrowserActionResult(success=False, error=str(e))

    async def click_element(self, selector: str, tab_id: Optional[str] = None) -> BrowserActionResult:
        """Click an element by CSS selector."""
        tab_id = tab_id or self._active_tab_id
        if not tab_id:
            return BrowserActionResult(success=False, error="No active tab")

        try:
            # Get session
            targets = await self._send_command("Target.getTargets")
            session_id = None
            for t in targets.get('targetInfos', []):
                if t['targetId'] == tab_id and 'sessionId' in t:
                    session_id = t['sessionId']
                    break

            if session_id:
                # Use Runtime to click
                script = f"""
                (() => {{
                    const el = document.querySelector('{selector}');
                    if (el) {{
                        el.click();
                        return true;
                    }}
                    return false;
                }})()
                """
                result = await self._send_command("Runtime.evaluate", {
                    "expression": script,
                    "returnByValue": True
                }, session_id=session_id)

                clicked = result.get('result', {}).get('value', False)
                if clicked:
                    return BrowserActionResult(success=True, message=f"Clicked element: {selector}")
                else:
                    return BrowserActionResult(success=False, error=f"Element not found: {selector}")
        except Exception as e:
            return BrowserActionResult(success=False, error=str(e))

    async def fill_form(self, selector: str, value: str, tab_id: Optional[str] = None) -> BrowserActionResult:
        """Fill a form field."""
        tab_id = tab_id or self._active_tab_id
        if not tab_id:
            return BrowserActionResult(success=False, error="No active tab")

        try:
            targets = await self._send_command("Target.getTargets")
            session_id = None
            for t in targets.get('targetInfos', []):
                if t['targetId'] == tab_id and 'sessionId' in t:
                    session_id = t['sessionId']
                    break

            if session_id:
                script = f"""
                (() => {{
                    const el = document.querySelector('{selector}');
                    if (el) {{
                        el.value = '{value.replace("'", "\\'")}';
                        el.dispatchEvent(new Event('input', {{bubbles: true}}));
                        el.dispatchEvent(new Event('change', {{bubbles: true}}));
                        return true;
                    }}
                    return false;
                }})()
                """
                result = await self._send_command("Runtime.evaluate", {
                    "expression": script,
                    "returnByValue": True
                }, session_id=session_id)

                filled = result.get('result', {}).get('value', False)
                if filled:
                    return BrowserActionResult(success=True, message=f"Filled form field: {selector}")
                else:
                    return BrowserActionResult(success=False, error=f"Field not found: {selector}")
        except Exception as e:
            return BrowserActionResult(success=False, error=str(e))

    async def scroll_page(self, direction: str = "down", amount: int = 500, tab_id: Optional[str] = None) -> BrowserActionResult:
        """Scroll the page."""
        tab_id = tab_id or self._active_tab_id
        if not tab_id:
            return BrowserActionResult(success=False, error="No active tab")

        try:
            targets = await self._send_command("Target.getTargets")
            session_id = None
            for t in targets.get('targetInfos', []):
                if t['targetId'] == tab_id and 'sessionId' in t:
                    session_id = t['sessionId']
                    break

            if session_id:
                delta = amount if direction == "down" else -amount
                script = f"window.scrollBy(0, {delta});"
                await self._send_command("Runtime.evaluate", {
                    "expression": script
                }, session_id=session_id)
                
                return BrowserActionResult(success=True, message=f"Scrolled {direction}")
        except Exception as e:
            return BrowserActionResult(success=False, error=str(e))

    async def execute_script(self, script: str, tab_id: Optional[str] = None) -> BrowserActionResult:
        """Execute arbitrary JavaScript."""
        tab_id = tab_id or self._active_tab_id
        if not tab_id:
            return BrowserActionResult(success=False, error="No active tab")

        try:
            targets = await self._send_command("Target.getTargets")
            session_id = None
            for t in targets.get('targetInfos', []):
                if t['targetId'] == tab_id and 'sessionId' in t:
                    session_id = t['sessionId']
                    break

            if session_id:
                result = await self._send_command("Runtime.evaluate", {
                    "expression": script,
                    "returnByValue": True
                }, session_id=session_id)

                value = result.get('result', {}).get('value')
                return BrowserActionResult(success=True, data=value)
        except Exception as e:
            return BrowserActionResult(success=False, error=str(e))

    async def download_file(self, url: str, save_path: Optional[str] = None) -> BrowserActionResult:
        """Trigger a file download."""
        if save_path is None:
            save_path = str(Path.home() / 'Downloads')
        
        # Navigate to URL to trigger download
        result = await self.navigate(url)
        if result.success:
            result.message = f"Download started for {url}"
        return result

    async def shutdown(self) -> None:
        """Close browser connection."""
        if self._websocket:
            await self._websocket.close()
            self._websocket = None
        self._tabs.clear()
        self._initialized = False
        logger.info("Browser controller shutdown")