"""
Permission Manager for JARVIS.
Checks and guides macOS permissions.
"""

import subprocess
import asyncio
from dataclasses import dataclass
from typing import Dict, List, Optional

from application.config_loader import get_config
from application.logging_setup import get_logger

logger = get_logger(__name__)


@dataclass
class PermissionStatus:
    """Status of a permission."""
    name: str
    granted: bool
    description: str
    how_to_grant: str = ""


class PermissionManager:
    """Manages macOS permissions for JARVIS."""

    PERMISSIONS = {
        'microphone': {
            'description': 'Access to microphone for voice commands',
            'check_cmd': ['osascript', '-e', 'tell application "System Events" to get name of first process'],
            'how_to_grant': 'System Settings > Privacy & Security > Microphone > Enable for Terminal/Python'
        },
        'accessibility': {
            'description': 'Control applications and system UI',
            'check_cmd': ['osascript', '-e', 'tell application "System Events" to get name of first process'],
            'how_to_grant': 'System Settings > Privacy & Security > Accessibility > Enable for Terminal/Python'
        },
        'screen_recording': {
            'description': 'Read screen content for browser automation',
            'check_cmd': ['osascript', '-e', 'tell application "System Events" to get name of first process'],
            'how_to_grant': 'System Settings > Privacy & Security > Screen Recording > Enable for Terminal/Python'
        },
        'automation': {
            'description': 'Control other applications via Apple Events',
            'check_cmd': ['osascript', '-e', 'tell application "Finder" to get name'],
            'how_to_grant': 'System Settings > Privacy & Security > Automation > Enable for Terminal/Python'
        },
        'full_disk_access': {
            'description': 'Access all files for file operations',
            'check_cmd': ['ls', '/Library/Application Support/com.apple.TCC'],
            'how_to_grant': 'System Settings > Privacy & Security > Full Disk Access > Enable for Terminal/Python'
        },
    }

    def __init__(self, config=None):
        self.config = config or get_config()

    async def check_all(self) -> Dict[str, bool]:
        """Check all permissions."""
        results = {}
        for perm_name in self.PERMISSIONS:
            results[perm_name] = await self.check_permission(perm_name)
        return results

    async def check_permission(self, permission: str) -> bool:
        """Check a specific permission."""
        if permission not in self.PERMISSIONS:
            return False

        perm_info = self.PERMISSIONS[permission]
        
        try:
            proc = await asyncio.create_subprocess_exec(
                *perm_info['check_cmd'],
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            await proc.communicate()
            return proc.returncode == 0
        except Exception:
            return False

    def get_permission_status(self, permission: str) -> PermissionStatus:
        """Get detailed permission status."""
        perm_info = self.PERMISSIONS.get(permission, {})
        granted = asyncio.run(self.check_permission(permission))
        
        return PermissionStatus(
            name=permission,
            granted=granted,
            description=perm_info.get('description', ''),
            how_to_grant=perm_info.get('how_to_grant', '')
        )

    async def request_permission_guidance(self, permission: str) -> str:
        """Get user-friendly guidance for granting permission."""
        perm_info = self.PERMISSIONS.get(permission, {})
        if not perm_info:
            return f"Unknown permission: {permission}"

        return f"""
To grant {permission} permission:

1. Open System Settings (⌘+Space, type "System Settings")
2. Go to Privacy & Security
3. Find {permission.replace('_', ' ').title()} in the list
4. Enable access for Terminal (or your Python app)

{perm_info.get('how_to_grant', '')}

After granting, restart JARVIS for changes to take effect.
"""

    def get_all_status(self) -> List[PermissionStatus]:
        """Get status of all permissions."""
        statuses = []
        for perm_name in self.PERMISSIONS:
            statuses.append(self.get_permission_status(perm_name))
        return statuses


class KeychainManager:
    """Manages secure credential storage in macOS Keychain."""

    SERVICE = "JARVIS"

    def __init__(self, config=None):
        self.config = config or get_config()
        self.service = self.config.security.keychain_service

    def store(self, account: str, secret: str) -> bool:
        """Store a secret in keychain."""
        try:
            # Delete existing first
            subprocess.run([
                'security', 'delete-generic-password',
                '-s', self.service,
                '-a', account
            ], capture_output=True)
            
            # Add new
            result = subprocess.run([
                'security', 'add-generic-password',
                '-s', self.service,
                '-a', account,
                '-w', secret
            ], capture_output=True)
            
            return result.returncode == 0
        except Exception as e:
            logger.error(f"Keychain store error: {e}")
            return False

    def retrieve(self, account: str) -> Optional[str]:
        """Retrieve a secret from keychain."""
        try:
            result = subprocess.run([
                'security', 'find-generic-password',
                '-s', self.service,
                '-a', account,
                '-w'
            ], capture_output=True, text=True)
            
            if result.returncode == 0:
                return result.stdout.strip()
        except Exception as e:
            logger.error(f"Keychain retrieve error: {e}")
        return None

    def delete(self, account: str) -> bool:
        """Delete a secret from keychain."""
        try:
            result = subprocess.run([
                'security', 'delete-generic-password',
                '-s', self.service,
                '-a', account
            ], capture_output=True)
            return result.returncode == 0
        except Exception as e:
            logger.error(f"Keychain delete error: {e}")
            return False

    def list_accounts(self) -> List[str]:
        """List all accounts in keychain for this service."""
        try:
            result = subprocess.run([
                'security', 'dump-keychain', '-d'
            ], capture_output=True, text=True)
            
            accounts = []
            for line in result.stdout.split('\n'):
                if f'svce="{self.service}"' in line:
                    # Extract account
                    import re
                    match = re.search(r'acct="([^"]+)"', line)
                    if match:
                        accounts.append(match.group(1))
            return accounts
        except Exception:
            return []