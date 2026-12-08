"""
Unit tests for Intent Recognizer.
"""

import pytest
from intent_engine.intent_recognizer import IntentRecognizer, IntentType, Intent
from application.config_loader import get_config


@pytest.fixture
def config():
    return get_config()


@pytest.fixture
def recognizer(config):
    rec = IntentRecognizer(config)
    return rec


@pytest.mark.asyncio
async def test_initialize(recognizer):
    assert await recognizer.initialize() is True


@pytest.mark.asyncio
async def test_open_app_intent(recognizer):
    await recognizer.initialize()
    intent = await recognizer.recognize("Open Brave")
    assert intent.type == IntentType.OPEN_APP
    assert intent.parameters.get('app_name') == 'Brave'
    assert intent.confidence > 0.7


@pytest.mark.asyncio
async def test_close_app_intent(recognizer):
    await recognizer.initialize()
    intent = await recognizer.recognize("Close Spotify")
    assert intent.type == IntentType.CLOSE_APP
    assert intent.parameters.get('app_name') == 'Spotify'


@pytest.mark.asyncio
async def test_switch_app_intent(recognizer):
    await recognizer.initialize()
    intent = await recognizer.recognize("Switch to Terminal")
    assert intent.type == IntentType.SWITCH_APP
    assert intent.parameters.get('app_name') == 'Terminal'


@pytest.mark.asyncio
async def test_search_web_intent(recognizer):
    await recognizer.initialize()
    intent = await recognizer.recognize("Search for Python tutorials")
    assert intent.type == IntentType.SEARCH_WEB
    assert intent.parameters.get('query') == 'Python tutorials'


@pytest.mark.asyncio
async def test_play_music_intent(recognizer):
    await recognizer.initialize()
    intent = await recognizer.recognize("Play Bohemian Rhapsody")
    assert intent.type == IntentType.PLAY_MUSIC
    assert 'Bohemian Rhapsody' in intent.parameters.get('query', '')


@pytest.mark.asyncio
async def test_play_video_intent(recognizer):
    await recognizer.initialize()
    intent = await recognizer.recognize("Play a MrBeast video")
    assert intent.type == IntentType.PLAY_VIDEO


@pytest.mark.asyncio
async def test_pause_resume_intent(recognizer):
    await recognizer.initialize()
    
    pause = await recognizer.recognize("Pause the music")
    assert pause.type == IntentType.PAUSE
    
    resume = await recognizer.recognize("Resume playback")
    assert resume.type == IntentType.RESUME


@pytest.mark.asyncio
async def test_volume_intent(recognizer):
    await recognizer.initialize()
    intent = await recognizer.recognize("Set volume to 50")
    assert intent.type == IntentType.SET_VOLUME
    assert intent.parameters.get('level') == '50'


@pytest.mark.asyncio
async def test_file_operations(recognizer):
    await recognizer.initialize()
    
    # Find files
    intent = await recognizer.recognize("Find PDF files in Documents")
    assert intent.type == IntentType.FIND_FILES
    
    # Create folder
    intent = await recognizer.recognize("Create a folder called Projects on Desktop")
    assert intent.type == IntentType.CREATE_FOLDER
    assert 'Projects' in intent.parameters.get('name', '')
    
    # Open folder
    intent = await recognizer.recognize("Open my Downloads folder")
    assert intent.type == IntentType.OPEN_FINDER


@pytest.mark.asyncio
async def test_system_control(recognizer):
    await recognizer.initialize()
    
    intent = await recognizer.recognize("Lock screen")
    assert intent.type == IntentType.LOCK_SCREEN
    
    intent = await recognizer.recognize("Take a screenshot")
    assert intent.type == IntentType.TAKE_SCREENSHOT


@pytest.mark.asyncio
async def test_greeting_help(recognizer):
    await recognizer.initialize()
    
    intent = await recognizer.recognize("Hello Jarvis")
    assert intent.type == IntentType.GREETING
    
    intent = await recognizer.recognize("Help")
    assert intent.type == IntentType.HELP


@pytest.mark.asyncio
async def test_memory_commands(recognizer):
    await recognizer.initialize()
    
    intent = await recognizer.recognize("Remember that I like jazz")
    assert intent.type == IntentType.REMEMBER
    assert 'jazz' in intent.parameters.get('content', '')
    
    intent = await recognizer.recognize("Show my memory")
    assert intent.type == IntentType.SHOW_MEMORY


@pytest.mark.asyncio
async def test_unknown_intent(recognizer):
    await recognizer.initialize()
    intent = await recognizer.recognize("asdfghjkl random nonsense")
    assert intent.type == IntentType.UNKNOWN
    assert intent.confidence == 0.0


@pytest.mark.asyncio
async def test_intent_descriptions(recognizer):
    await recognizer.initialize()
    
    desc = recognizer.get_intent_description(IntentType.OPEN_APP)
    assert "Open an application" in desc
    
    desc = recognizer.get_intent_description(IntentType.PLAY_MUSIC)
    assert "Play music" in desc


if __name__ == '__main__':
    pytest.main([__file__, '-v'])