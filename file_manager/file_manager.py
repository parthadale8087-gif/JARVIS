"""
File Manager for JARVIS.
Handles file operations: search, create, move, copy, delete, organize.
"""

import asyncio
import os
import shutil
import stat
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Dict, Any, Tuple

from application.config_loader import get_config
from application.logging_setup import get_logger

logger = get_logger(__name__)


@dataclass
class FileInfo:
    """Information about a file or directory."""
    path: str
    name: str
    is_dir: bool
    size: int
    modified: datetime
    created: datetime
    permissions: str
    extension: str = ""


@dataclass
class FileOperationResult:
    """Result of a file operation."""
    success: bool
    message: str = ""
    data: Any = None
    error: str = ""
    affected_paths: List[str] = None


class FileManager:
    """Manages file operations on macOS."""

    def __init__(self, config=None):
        self.config = config or get_config()
        self._home = Path.home()
        self._common_dirs = {
            'desktop': self._home / 'Desktop',
            'downloads': self._home / 'Downloads',
            'documents': self._home / 'Documents',
            'pictures': self._home / 'Pictures',
            'movies': self._home / 'Movies',
            'music': self._home / 'Music',
            'applications': Path('/Applications'),
        }
        self._initialized = False

    async def initialize(self) -> bool:
        """Initialize file manager."""
        self._initialized = True
        logger.info("File manager initialized")
        return True

    def _resolve_path(self, path: str) -> Path:
        """Resolve a path string to absolute Path, handling ~ and relative paths."""
        path = path.strip()
        
        # Handle special keywords
        path_lower = path.lower()
        for keyword, dir_path in self._common_dirs.items():
            if path_lower == keyword or path_lower.startswith(keyword + '/') or path_lower.startswith(keyword + '\\'):
                path = str(dir_path / path[len(keyword):].lstrip('/\\'))
                break
        
        # Expand user and resolve
        return Path(path).expanduser().resolve()

    def _get_file_info(self, path: Path) -> FileInfo:
        """Get detailed file info."""
        stat_result = path.stat()
        return FileInfo(
            path=str(path),
            name=path.name,
            is_dir=path.is_dir(),
            size=stat_result.st_size,
            modified=datetime.fromtimestamp(stat_result.st_mtime),
            created=datetime.fromtimestamp(stat_result.st_ctime),
            permissions=oct(stat_result.st_mode)[-3:],
            extension=path.suffix.lower() if path.is_file() else ""
        )

    # --- Search Operations ---

    async def find_files(self, pattern: str, location: str = "~", 
                         recursive: bool = True, max_results: int = 100) -> FileOperationResult:
        """Find files matching pattern."""
        try:
            search_path = self._resolve_path(location)
            if not search_path.exists():
                return FileOperationResult(success=False, error=f"Location not found: {location}")

            results = []
            
            if recursive:
                # Use rglob for recursive search
                for item in search_path.rglob(pattern):
                    if len(results) >= max_results:
                        break
                    results.append(self._get_file_info(item))
            else:
                # Non-recursive
                for item in search_path.glob(pattern):
                    if len(results) >= max_results:
                        break
                    results.append(self._get_file_info(item))

            # Sort by modification time (newest first)
            results.sort(key=lambda f: f.modified, reverse=True)

            return FileOperationResult(
                success=True,
                message=f"Found {len(results)} files",
                data=[self._file_info_to_dict(f) for f in results]
            )
        except Exception as e:
            return FileOperationResult(success=False, error=str(e))

    async def find_recent_files(self, location: str = "~", days: int = 7, 
                                max_results: int = 50) -> FileOperationResult:
        """Find recently modified files."""
        try:
            search_path = self._resolve_path(location)
            cutoff = datetime.now().timestamp() - (days * 86400)
            
            results = []
            for item in search_path.rglob('*'):
                if item.is_file():
                    try:
                        if item.stat().st_mtime >= cutoff:
                            results.append(self._get_file_info(item))
                            if len(results) >= max_results:
                                break
                    except (OSError, PermissionError):
                        continue

            results.sort(key=lambda f: f.modified, reverse=True)
            
            return FileOperationResult(
                success=True,
                message=f"Found {len(results)} recent files",
                data=[self._file_info_to_dict(f) for f in results]
            )
        except Exception as e:
            return FileOperationResult(success=False, error=str(e))

    async def find_largest_files(self, location: str = "~", max_results: int = 20) -> FileOperationResult:
        """Find largest files in a directory."""
        try:
            search_path = self._resolve_path(location)
            
            files_with_size = []
            for item in search_path.rglob('*'):
                if item.is_file():
                    try:
                        size = item.stat().st_size
                        files_with_size.append((size, item))
                    except (OSError, PermissionError):
                        continue

            files_with_size.sort(key=lambda x: x[0], reverse=True)
            
            results = [self._get_file_info(item) for _, item in files_with_size[:max_results]]
            
            return FileOperationResult(
                success=True,
                message=f"Found {len(results)} largest files",
                data=[self._file_info_to_dict(f) for f in results]
            )
        except Exception as e:
            return FileOperationResult(success=False, error=str(e))

    # --- Creation Operations ---

    async def create_folder(self, path: str, folder_name: str = None) -> FileOperationResult:
        """Create a folder."""
        try:
            base_path = self._resolve_path(path)
            if folder_name:
                full_path = base_path / folder_name
            else:
                full_path = base_path

            full_path.mkdir(parents=True, exist_ok=True)
            
            return FileOperationResult(
                success=True,
                message=f"Created folder: {full_path}",
                data=str(full_path)
            )
        except Exception as e:
            return FileOperationResult(success=False, error=str(e))

    async def create_file(self, path: str, content: str = "", 
                          overwrite: bool = False) -> FileOperationResult:
        """Create a file with optional content."""
        try:
            file_path = self._resolve_path(path)
            
            # Create parent directories
            file_path.parent.mkdir(parents=True, exist_ok=True)
            
            if file_path.exists() and not overwrite:
                return FileOperationResult(
                    success=False, 
                    error=f"File already exists: {file_path}"
                )

            file_path.write_text(content, encoding='utf-8')
            
            return FileOperationResult(
                success=True,
                message=f"Created file: {file_path}",
                data=str(file_path)
            )
        except Exception as e:
            return FileOperationResult(success=False, error=str(e))

    # --- Read Operations ---

    async def read_file(self, path: str, max_size: int = 1024*1024) -> FileOperationResult:
        """Read file contents."""
        try:
            file_path = self._resolve_path(path)
            
            if not file_path.exists():
                return FileOperationResult(success=False, error="File not found")
            
            if file_path.is_dir():
                return FileOperationResult(success=False, error="Path is a directory")
            
            size = file_path.stat().st_size
            if size > max_size:
                return FileOperationResult(
                    success=False, 
                    error=f"File too large ({size} bytes > {max_size})"
                )

            content = file_path.read_text(encoding='utf-8')
            
            return FileOperationResult(
                success=True,
                message=f"Read file: {file_path}",
                data={"content": content, "size": size, "path": str(file_path)}
            )
        except UnicodeDecodeError:
            return FileOperationResult(success=False, error="File is binary, cannot read as text")
        except Exception as e:
            return FileOperationResult(success=False, error=str(e))

    async def list_directory(self, path: str = "~", show_hidden: bool = False) -> FileOperationResult:
        """List directory contents."""
        try:
            dir_path = self._resolve_path(path)
            
            if not dir_path.exists():
                return FileOperationResult(success=False, error="Directory not found")
            
            if not dir_path.is_dir():
                return FileOperationResult(success=False, error="Path is not a directory")

            items = []
            for item in sorted(dir_path.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
                if not show_hidden and item.name.startswith('.'):
                    continue
                
                try:
                    items.append(self._file_info_to_dict(self._get_file_info(item)))
                except (OSError, PermissionError):
                    continue

            return FileOperationResult(
                success=True,
                message=f"Listed {len(items)} items in {dir_path}",
                data=items
            )
        except Exception as e:
            return FileOperationResult(success=False, error=str(e))

    # --- Modification Operations ---

    async def copy(self, source: str, destination: str, 
                   overwrite: bool = False) -> FileOperationResult:
        """Copy file or directory."""
        try:
            src_path = self._resolve_path(source)
            dst_path = self._resolve_path(destination)
            
            if not src_path.exists():
                return FileOperationResult(success=False, error="Source not found")

            # If destination is a directory, copy into it
            if dst_path.exists() and dst_path.is_dir():
                dst_path = dst_path / src_path.name

            if dst_path.exists() and not overwrite:
                return FileOperationResult(success=False, error="Destination exists")

            if src_path.is_dir():
                shutil.copytree(src_path, dst_path, dirs_exist_ok=overwrite)
            else:
                dst_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_path, dst_path)

            return FileOperationResult(
                success=True,
                message=f"Copied {src_path} to {dst_path}",
                data=str(dst_path)
            )
        except Exception as e:
            return FileOperationResult(success=False, error=str(e))

    async def move(self, source: str, destination: str, 
                   overwrite: bool = False) -> FileOperationResult:
        """Move file or directory."""
        try:
            src_path = self._resolve_path(source)
            dst_path = self._resolve_path(destination)
            
            if not src_path.exists():
                return FileOperationResult(success=False, error="Source not found")

            if dst_path.exists() and dst_path.is_dir():
                dst_path = dst_path / src_path.name

            if dst_path.exists() and not overwrite:
                return FileOperationResult(success=False, error="Destination exists")

            dst_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src_path), str(dst_path))

            return FileOperationResult(
                success=True,
                message=f"Moved {src_path} to {dst_path}",
                data=str(dst_path)
            )
        except Exception as e:
            return FileOperationResult(success=False, error=str(e))

    async def rename(self, path: str, new_name: str) -> FileOperationResult:
        """Rename file or directory."""
        try:
            src_path = self._resolve_path(path)
            dst_path = src_path.parent / new_name
            
            if not src_path.exists():
                return FileOperationResult(success=False, error="Source not found")
            
            if dst_path.exists():
                return FileOperationResult(success=False, error="Destination exists")

            src_path.rename(dst_path)

            return FileOperationResult(
                success=True,
                message=f"Renamed {src_path.name} to {new_name}",
                data=str(dst_path)
            )
        except Exception as e:
            return FileOperationResult(success=False, error=str(e))

    async def delete(self, path: str, use_trash: bool = True) -> FileOperationResult:
        """Delete file or directory (move to trash by default)."""
        try:
            target_path = self._resolve_path(path)
            
            if not target_path.exists():
                return FileOperationResult(success=False, error="Path not found")

            if use_trash:
                # Use macOS trash via osascript
                script = f'''
                tell application "Finder"
                    move POSIX file "{target_path}" to trash
                end tell
                '''
                proc = await asyncio.create_subprocess_exec(
                    'osascript', '-e', script,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE
                )
                await proc.communicate()
                
                if proc.returncode == 0:
                    return FileOperationResult(
                        success=True,
                        message=f"Moved to trash: {target_path}",
                        data=str(target_path)
                    )
            
            # Direct delete
            if target_path.is_dir():
                shutil.rmtree(target_path)
            else:
                target_path.unlink()

            return FileOperationResult(
                success=True,
                message=f"Deleted: {target_path}",
                data=str(target_path)
            )
        except Exception as e:
            return FileOperationResult(success=False, error=str(e))

    # --- Organization Operations ---

    async def organize_by_type(self, path: str) -> FileOperationResult:
        """Organize files in directory by type/extension."""
        try:
            dir_path = self._resolve_path(path)
            
            if not dir_path.exists() or not dir_path.is_dir():
                return FileOperationResult(success=False, error="Directory not found")

            type_map = {
                'images': ['.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tiff', '.webp', '.heic'],
                'videos': ['.mp4', '.mov', '.avi', '.mkv', '.webm', '.flv', '.wmv'],
                'audio': ['.mp3', '.wav', '.flac', '.aac', '.ogg', '.m4a', '.wma'],
                'documents': ['.pdf', '.doc', '.docx', '.txt', '.rtf', '.odt', '.pages'],
                'spreadsheets': ['.xls', '.xlsx', '.csv', '.numbers'],
                'presentations': ['.ppt', '.pptx', '.key'],
                'archives': ['.zip', '.rar', '.7z', '.tar', '.gz', '.bz2'],
                'code': ['.py', '.js', '.ts', '.html', '.css', '.json', '.xml', '.yaml', '.md'],
                'apps': ['.app', '.dmg', '.pkg', '.exe', '.msi'],
            }

            moved = 0
            for item in dir_path.iterdir():
                if item.is_file():
                    ext = item.suffix.lower()
                    for category, extensions in type_map.items():
                        if ext in extensions:
                            cat_dir = dir_path / category
                            cat_dir.mkdir(exist_ok=True)
                            dst = cat_dir / item.name
                            if not dst.exists():
                                shutil.move(str(item), str(dst))
                                moved += 1
                            break

            return FileOperationResult(
                success=True,
                message=f"Organized {moved} files by type",
                data={"moved": moved}
            )
        except Exception as e:
            return FileOperationResult(success=False, error=str(e))

    async def organize_by_date(self, path: str, granularity: str = "month") -> FileOperationResult:
        """Organize files by creation/modification date."""
        try:
            dir_path = self._resolve_path(path)
            
            if not dir_path.exists() or not dir_path.is_dir():
                return FileOperationResult(success=False, error="Directory not found")

            moved = 0
            for item in dir_path.iterdir():
                if item.is_file():
                    try:
                        mtime = datetime.fromtimestamp(item.stat().st_mtime)
                        
                        if granularity == "year":
                            folder_name = mtime.strftime("%Y")
                        elif granularity == "month":
                            folder_name = mtime.strftime("%Y-%m")
                        elif granularity == "day":
                            folder_name = mtime.strftime("%Y-%m-%d")
                        else:
                            folder_name = mtime.strftime("%Y-%m")

                        date_dir = dir_path / folder_name
                        date_dir.mkdir(exist_ok=True)
                        dst = date_dir / item.name
                        
                        if not dst.exists():
                            shutil.move(str(item), str(dst))
                            moved += 1
                    except (OSError, PermissionError):
                        continue

            return FileOperationResult(
                success=True,
                message=f"Organized {moved} files by date ({granularity})",
                data={"moved": moved}
            )
        except Exception as e:
            return FileOperationResult(success=False, error=str(e))

    # --- Utility ---

    def _file_info_to_dict(self, info: FileInfo) -> Dict:
        return {
            "path": info.path,
            "name": info.name,
            "is_dir": info.is_dir,
            "size": info.size,
            "size_human": self._human_size(info.size),
            "modified": info.modified.isoformat(),
            "created": info.created.isoformat(),
            "permissions": info.permissions,
            "extension": info.extension
        }

    def _human_size(self, size: int) -> str:
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size < 1024:
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} PB"

    async def get_disk_usage(self, path: str = "~") -> FileOperationResult:
        """Get disk usage for a path."""
        try:
            target_path = self._resolve_path(path)
            
            total, used, free = shutil.disk_usage(target_path)
            
            return FileOperationResult(
                success=True,
                message=f"Disk usage for {target_path}",
                data={
                    "total": total,
                    "used": used,
                    "free": free,
                    "total_human": self._human_size(total),
                    "used_human": self._human_size(used),
                    "free_human": self._human_size(free),
                    "percent_used": (used / total) * 100
                }
            )
        except Exception as e:
            return FileOperationResult(success=False, error=str(e))

    async def shutdown(self) -> None:
        """Shutdown file manager."""
        self._initialized = False
        logger.info("File manager shutdown")