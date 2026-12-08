"""
Unit tests for Music Controller.
"""

import pytest
from unittest.mock import Mock, AsyncMock, MagicMock
from music_control.music_controller import MusicController, MediaType, SearchResult
from application.config_loader import get_config


@pytest.fixture
def config():
    return get_config()


@pytest.fixture
def music_controller(config):
    mc = MusicController(config)
    # Mock browser
    mc._browser = AsyncMock()
    return mc


@pytest.mark.asyncio
async def test_initialize(music_controller):
    assert await music_controller.initialize() is True


@pytest.mark.asyncio
async def test_detect_media_type_music(music_controller):
    await music_controller.initialize()
    
    assert music_controller.detect_media_type("Play Bohemian Rhapsody") == MediaType.MUSIC
    assert music_controller.detect_media_type("Play some jazz music") == MediaType.MUSIC
    assert music_controller.detect_media_type("Put on music") == MediaType.MUSIC
    assert music_controller.detect_media_type("Play song by Queen") == MediaType.MUSIC


@pytest.mark.asyncio
async def test_detect_media_type_video(music_controller):
    await music_controller.initialize()
    
    assert music_controller.detect_media_type("Play a MrBeast video") == MediaType.VIDEO
    assert music_controller.detect_media_type("Watch MKBHD latest") == MediaType.VIDEO
    assert music_controller.detect_media_type("Open YouTube and play trailer") == MediaType.VIDEO


@pytest.mark.asyncio
async def test_detect_media_type_unknown(music_controller):
    await music_controller.initialize()
    
    # Default to MUSIC for "play" commands
    assert music_controller.detect_media_type("Play something") == MediaType.MUSIC


@pytest.mark.asyncio
async def test_rank_results(music_controller):
    await music_controller.initialize()
    
    results = [
        SearchResult(title="Bohemian Rhapsody", artist="Queen", source="youtube_music"),
        SearchResult(title="Bohemian Rhapsody Cover", artist="Random", source="youtube"),
        SearchResult(title="Queen - Bohemian Rhapsody (Official)", artist="Queen", source="youtube_music"),
        SearchResult(title="Rhapsody in Blue", artist="Gershwin", source="youtube_music"),
    ]
    
    ranked = music_controller.rank_results("Bohemian Rhapsody Queen", results, MediaType.MUSIC)
    
    # Official version should rank highest
    assert ranked[0].title == "Queen - Bohemian Rhapsody (Official)"
    assert ranked[0].score > ranked[1].score


@pytest.mark.asyncio
async def test_find_best_match(music_controller):
    await music_controller.initialize()
    
    # Mock rank_results to return pre-ranked results
    original_rank = music_controller.rank_results
    
    def mock_rank(query, results, media_type):
        # Return results sorted by their existing score
        return sorted(results, key=lambda r: r.score, reverse=True)
    
    music_controller.rank_results = mock_rank
    
    try:
        results = [
            SearchResult(title="Exact Match", artist="Artist", source="youtube_music", score=90),
            SearchResult(title="Close Match", artist="Artist", source="youtube_music", score=60),
            SearchResult(title="Poor Match", artist="Different", source="youtube", score=20),
        ]
        
        # High threshold
        music_controller.music_config.fuzzy_match_threshold = 0.8
        best = music_controller.find_best_match("query", results, MediaType.MUSIC)
        assert best is not None
        assert best.title == "Exact Match"
        
        # Low threshold
        music_controller.music_config.fuzzy_match_threshold = 0.3
        best = music_controller.find_best_match("query", results, MediaType.MUSIC)
        assert best is not None
        
        # No match
        music_controller.music_config.fuzzy_match_threshold = 0.95
        best = music_controller.find_best_match("query", results, MediaType.MUSIC)
        assert best is None
    finally:
        music_controller.rank_results = original_rank


@pytest.mark.asyncio
async def test_pending_results(music_controller):
    await music_controller.initialize()
    
    results = [
        SearchResult(title="Song 1", artist="Artist A"),
        SearchResult(title="Song 2", artist="Artist B"),
        SearchResult(title="Song 3", artist="Artist C"),
    ]
    
    music_controller._pending_results = results
    
    # Get pending
    pending = music_controller.get_pending_results()
    assert len(pending) == 3
    
    # Select
    selected = music_controller.select_pending_result(1)
    assert selected.title == "Song 2"
    
    # Invalid index
    selected = music_controller.select_pending_result(10)
    assert selected is None


@pytest.mark.asyncio
async def test_playback_state(music_controller):
    await music_controller.initialize()
    
    # Mock browser execute_script to return no video element
    from unittest.mock import MagicMock
    mock_result = MagicMock()
    mock_result.success = True
    mock_result.data = None
    music_controller._browser.execute_script = AsyncMock(return_value=mock_result)
    
    # Initial state
    state = await music_controller.get_current_status()
    assert state.is_playing is False
    assert state.current_title == ""


if __name__ == '__main__':
    pytest.main([__file__, '-v'])