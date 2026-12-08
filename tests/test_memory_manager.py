"""
Unit tests for Memory Manager.
"""

import pytest
import tempfile
import os
from memory.memory_manager import MemoryManager, ConversationEntry, LongTermMemory
from application.config_loader import get_config


@pytest.fixture
def config():
    config = get_config()
    # Use temp database for testing
    with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
        temp_db = f.name
    config.memory.database_path = temp_db
    yield config
    # Cleanup
    if os.path.exists(temp_db):
        os.unlink(temp_db)


@pytest.fixture
def memory(config):
    mem = MemoryManager(config)
    return mem


@pytest.mark.asyncio
async def test_initialize(memory):
    assert await memory.initialize() is True
    assert memory._initialized is True


@pytest.mark.asyncio
async def test_conversation_history(memory):
    await memory.initialize()
    
    # Add conversations
    id1 = memory.add_conversation("Hello", "Hi there!", "greeting", True)
    id2 = memory.add_conversation("Open Brave", "Opening Brave...", "open_app", True)
    
    assert id1 == 1
    assert id2 == 2
    
    # Get recent
    recent = memory.get_recent_conversations(5)
    assert len(recent) == 2
    assert recent[0].user_input == "Hello"
    assert recent[1].user_input == "Open Brave"
    
    # Get context
    context = memory.get_conversation_context(2)
    assert "Hello" in context
    assert "Open Brave" in context


@pytest.mark.asyncio
async def test_long_term_memory(memory):
    await memory.initialize()
    
    # Set memories
    memory.set_memory("browser", "brave", "preferences", 1.0, ["browser", "default"])
    memory.set_memory("music_service", "youtube_music", "preferences", 0.9)
    
    # Get memories
    browser = memory.get_memory("browser")
    assert browser == "brave"
    
    music = memory.get_memory("music_service")
    assert music == "youtube_music"
    
    # Non-existent
    assert memory.get_memory("nonexistent", "default") == "default"
    
    # Search
    results = memory.search_memories("browser")
    assert len(results) >= 1
    assert any(r.key == "browser" for r in results)
    
    # By category
    prefs = memory.get_memories_by_category("preferences")
    assert len(prefs) >= 2


@pytest.mark.asyncio
async def test_user_preferences(memory):
    await memory.initialize()
    
    memory.set_preference("theme", "dark", "ui", "explicit", 1.0)
    memory.set_preference("voice", "af_heart", "speech", "learned", 0.8)
    
    theme = memory.get_preference("theme")
    assert theme == "dark"
    
    voice = memory.get_preference("voice")
    assert voice == "af_heart"
    
    prefs = memory.get_preferences_by_category("ui")
    assert len(prefs) >= 1


@pytest.mark.asyncio
async def test_command_history(memory):
    await memory.initialize()
    
    memory.log_command("Open Brave", "open_app", True, 150)
    memory.log_command("Play music", "play_music", True, 200)
    memory.log_command("Delete file", "delete_file", False, 50, "Permission denied")
    
    stats = memory.get_command_stats(7)
    assert stats['total_commands'] == 3
    assert stats['successful_commands'] == 2
    assert stats['success_rate'] == 2/3
    assert len(stats['by_intent']) == 3


@pytest.mark.asyncio
async def test_pending_clarifications(memory):
    await memory.initialize()
    
    # Store clarification
    id1 = memory.store_clarification("session1", "Play music", ["Song A", "Song B"])
    
    # Get pending
    clarification = memory.get_pending_clarification("session1")
    assert clarification is not None
    assert clarification['original_query'] == "Play music"
    assert clarification['options'] == ["Song A", "Song B"]
    assert clarification['selected_option'] == -1
    
    # Resolve
    result = memory.resolve_clarification(id1, 1)
    assert result is True
    
    # Should be gone now
    clarification = memory.get_pending_clarification("session1")
    assert clarification is None


@pytest.mark.asyncio
async def test_export_import(memory):
    await memory.initialize()
    
    memory.add_conversation("Test", "Response", "test", True)
    memory.set_memory("test_key", "test_value", "test")
    memory.set_preference("test_pref", "test_val", "test")
    
    with tempfile.NamedTemporaryFile(suffix='.json', delete=False) as f:
        export_path = f.name
    
    try:
        result = memory.export_memory(export_path)
        assert result is True
        
        # Verify file exists and has content
        assert os.path.exists(export_path)
        with open(export_path) as f:
            import json
            data = json.load(f)
            assert 'conversations' in data
            assert 'long_term_memories' in data
            assert 'user_preferences' in data
    finally:
        if os.path.exists(export_path):
            os.unlink(export_path)


@pytest.mark.asyncio
async def test_stats(memory):
    await memory.initialize()
    
    stats = memory.get_stats()
    assert 'conversations' in stats
    assert 'long_term_memories' in stats
    assert 'user_preferences' in stats
    assert 'command_history' in stats
    assert 'pending_clarifications' in stats


@pytest.mark.asyncio
async def test_delete_operations(memory):
    await memory.initialize()
    
    memory.set_memory("to_delete", "value", "test")
    assert memory.get_memory("to_delete") == "value"
    
    result = memory.delete_memory("to_delete")
    assert result is True
    assert memory.get_memory("to_delete", "default") == "default"
    
    # Delete non-existent
    result = memory.delete_memory("nonexistent")
    assert result is False


if __name__ == '__main__':
    pytest.main([__file__, '-v'])