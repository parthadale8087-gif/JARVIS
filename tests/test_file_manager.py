"""
Unit tests for File Manager.
"""

import pytest
import tempfile
import os
from pathlib import Path
from unittest.mock import AsyncMock, patch
from file_manager.file_manager import FileManager, FileInfo
from application.config_loader import get_config


@pytest.fixture
def config():
    return get_config()


@pytest.fixture
def file_manager(config):
    fm = FileManager(config)
    return fm


@pytest.mark.asyncio
async def test_initialize(file_manager):
    assert await file_manager.initialize() is True


@pytest.mark.asyncio
async def test_resolve_path(file_manager):
    await file_manager.initialize()
    
    # Test home expansion
    path = file_manager._resolve_path("~/Documents")
    assert path == Path.home() / "Documents"
    
    # Test special keywords
    path = file_manager._resolve_path("desktop")
    assert path == Path.home() / "Desktop"
    
    path = file_manager._resolve_path("downloads")
    assert path == Path.home() / "Downloads"


@pytest.mark.asyncio
async def test_create_folder(file_manager):
    await file_manager.initialize()
    
    with tempfile.TemporaryDirectory() as tmpdir:
        result = await file_manager.create_folder(tmpdir, "test_folder")
        assert result.success is True
        assert os.path.exists(os.path.join(tmpdir, "test_folder"))


@pytest.mark.asyncio
async def test_create_file(file_manager):
    await file_manager.initialize()
    
    with tempfile.TemporaryDirectory() as tmpdir:
        file_path = os.path.join(tmpdir, "test.txt")
        result = await file_manager.create_file(file_path, "Hello World")
        assert result.success is True
        
        with open(file_path) as f:
            content = f.read()
        assert content == "Hello World"
        
        # Test overwrite protection
        result = await file_manager.create_file(file_path, "New content", overwrite=False)
        assert result.success is False


@pytest.mark.asyncio
async def test_read_file(file_manager):
    await file_manager.initialize()
    
    with tempfile.TemporaryDirectory() as tmpdir:
        file_path = os.path.join(tmpdir, "test.txt")
        with open(file_path, 'w') as f:
            f.write("Test content")
        
        result = await file_manager.read_file(file_path)
        assert result.success is True
        assert result.data['content'] == "Test content"


@pytest.mark.asyncio
async def test_list_directory(file_manager):
    await file_manager.initialize()
    
    with tempfile.TemporaryDirectory() as tmpdir:
        # Create test files
        (Path(tmpdir) / "file1.txt").write_text("1")
        (Path(tmpdir) / "file2.py").write_text("2")
        (Path(tmpdir) / "subdir").mkdir()
        
        result = await file_manager.list_directory(tmpdir)
        assert result.success is True
        assert len(result.data) >= 3
        
        names = [item['name'] for item in result.data]
        assert "file1.txt" in names
        assert "file2.py" in names
        assert "subdir" in names


@pytest.mark.asyncio
async def test_copy_file(file_manager):
    await file_manager.initialize()
    
    with tempfile.TemporaryDirectory() as tmpdir:
        src = os.path.join(tmpdir, "source.txt")
        dst = os.path.join(tmpdir, "dest.txt")
        
        with open(src, 'w') as f:
            f.write("Source content")
        
        result = await file_manager.copy(src, dst)
        assert result.success is True
        assert os.path.exists(dst)
        
        with open(dst) as f:
            assert f.read() == "Source content"


@pytest.mark.asyncio
async def test_move_file(file_manager):
    await file_manager.initialize()
    
    with tempfile.TemporaryDirectory() as tmpdir:
        src = os.path.join(tmpdir, "source.txt")
        dst = os.path.join(tmpdir, "moved.txt")
        
        with open(src, 'w') as f:
            f.write("Move me")
        
        result = await file_manager.move(src, dst)
        assert result.success is True
        assert os.path.exists(dst)
        assert not os.path.exists(src)
        
        with open(dst) as f:
            assert f.read() == "Move me"


@pytest.mark.asyncio
async def test_rename_file(file_manager):
    await file_manager.initialize()
    
    with tempfile.TemporaryDirectory() as tmpdir:
        src = os.path.join(tmpdir, "old_name.txt")
        with open(src, 'w') as f:
            f.write("Content")
        
        result = await file_manager.rename(src, "new_name.txt")
        assert result.success is True
        assert os.path.exists(os.path.join(tmpdir, "new_name.txt"))
        assert not os.path.exists(src)


@pytest.mark.asyncio
async def test_organize_by_type(file_manager):
    await file_manager.initialize()
    
    with tempfile.TemporaryDirectory() as tmpdir:
        # Create files of different types
        (Path(tmpdir) / "photo.jpg").write_text("img")
        (Path(tmpdir) / "document.pdf").write_text("doc")
        (Path(tmpdir) / "song.mp3").write_text("audio")
        (Path(tmpdir) / "video.mp4").write_text("vid")
        (Path(tmpdir) / "script.py").write_text("code")
        
        result = await file_manager.organize_by_type(tmpdir)
        assert result.success is True
        assert result.data['moved'] == 5
        
        # Check organization
        assert os.path.exists(os.path.join(tmpdir, "images", "photo.jpg"))
        assert os.path.exists(os.path.join(tmpdir, "documents", "document.pdf"))
        assert os.path.exists(os.path.join(tmpdir, "audio", "song.mp3"))
        assert os.path.exists(os.path.join(tmpdir, "videos", "video.mp4"))
        assert os.path.exists(os.path.join(tmpdir, "code", "script.py"))


@pytest.mark.asyncio
async def test_organize_by_date(file_manager):
    await file_manager.initialize()
    
    with tempfile.TemporaryDirectory() as tmpdir:
        # Create files (dates will be current)
        (Path(tmpdir) / "file1.txt").write_text("1")
        (Path(tmpdir) / "file2.txt").write_text("2")
        
        result = await file_manager.organize_by_date(tmpdir, "month")
        assert result.success is True
        assert result.data['moved'] == 2


@pytest.mark.asyncio
async def test_find_files(file_manager):
    await file_manager.initialize()
    
    with tempfile.TemporaryDirectory() as tmpdir:
        (Path(tmpdir) / "test1.txt").write_text("1")
        (Path(tmpdir) / "test2.py").write_text("2")
        (Path(tmpdir) / "other.pdf").write_text("3")
        (Path(tmpdir) / "test3.txt").write_text("3")
        subdir = Path(tmpdir) / "subdir"
        subdir.mkdir()
        (subdir / "nested.txt").write_text("4")
        
        result = await file_manager.find_files("*.txt", tmpdir, recursive=True)
        assert result.success is True
        assert len(result.data) >= 3
        
        names = [item['name'] for item in result.data]
        assert "test1.txt" in names
        assert "test3.txt" in names
        assert "nested.txt" in names


@pytest.mark.asyncio
async def test_human_size(file_manager):
    await file_manager.initialize()
    
    assert file_manager._human_size(500) == "500.0 B"
    assert file_manager._human_size(1024) == "1.0 KB"
    assert file_manager._human_size(1024*1024) == "1.0 MB"
    assert file_manager._human_size(1024*1024*1024) == "1.0 GB"


if __name__ == '__main__':
    pytest.main([__file__, '-v'])