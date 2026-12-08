"""
Music Controller for JARVIS.
Handles YouTube Music, YouTube video playback with intelligent search and matching.
"""

import asyncio
import re
import urllib.parse
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Dict, List, Optional, Any, Tuple
from enum import Enum

from application.config_loader import get_config
from application.logging_setup import get_logger

logger = get_logger(__name__)


class MediaType(Enum):
    MUSIC = "music"
    VIDEO = "video"
    UNKNOWN = "unknown"


@dataclass
class SearchResult:
    """A search result from YouTube/YouTube Music."""
    title: str
    artist: str = ""
    duration: str = ""
    url: str = ""
    video_id: str = ""
    thumbnail: str = ""
    source: str = "youtube"  # youtube, youtube_music
    score: float = 0.0
    metadata: Dict = field(default_factory=dict)


@dataclass
class PlaybackState:
    """Current playback state."""
    is_playing: bool = False
    current_title: str = ""
    current_artist: str = ""
    current_url: str = ""
    position: float = 0.0
    duration: float = 0.0
    volume: float = 1.0
    source: str = ""


class MusicController:
    """Controls music and video playback via browser."""

    def __init__(self, config=None):
        self.config = config or get_config()
        self.music_config = self.config.music
        self._browser = None
        self._state = PlaybackState()
        self._pending_results: List[SearchResult] = []
        _initialized = False

    def set_browser(self, browser) -> None:
        """Set browser controller reference."""
        self._browser = browser

    async def initialize(self) -> bool:
        """Initialize music controller."""
        self._initialized = True
        logger.info("Music controller initialized")
        return True

    # --- Search ---

    async def search(self, query: str, media_type: MediaType = MediaType.MUSIC, 
                     limit: int = None) -> List[SearchResult]:
        """Search for music or videos."""
        limit = limit or self.music_config.search_limit
        
        if media_type == MediaType.MUSIC:
            return await self._search_youtube_music(query, limit)
        else:
            return await self._search_youtube(query, limit)

    async def _search_youtube_music(self, query: str, limit: int) -> List[SearchResult]:
        """Search YouTube Music."""
        search_url = f"https://music.youtube.com/search?q={urllib.parse.quote(query)}"
        
        if not self._browser:
            logger.warning("Browser not available for search")
            return []

        # Navigate to search page
        result = await self._browser.navigate(search_url)
        if not result.success:
            return []

        # Wait for results to load
        await asyncio.sleep(2)

        # Extract results via JavaScript
        script = f"""
        (() => {{
            const results = [];
            const items = document.querySelectorAll('ytmusic-responsive-list-item-renderer, ytmusic-two-row-item-renderer');
            for (let i = 0; i < Math.min(items.length, {limit}); i++) {{
                const item = items[i];
                const titleEl = item.querySelector('[id="title"]') || item.querySelector('.title');
                const artistEl = item.querySelector('[id="byline"]') || item.querySelector('.byline');
                const linkEl = item.querySelector('a[href*="/watch"]');
                const imgEl = item.querySelector('img');
                
                if (titleEl) {{
                    results.push({{
                        title: titleEl.textContent?.trim() || '',
                        artist: artistEl?.textContent?.trim() || '',
                        url: linkEl?.href || '',
                        videoId: linkEl?.href?.split('v=')[1]?.split('&')[0] || '',
                        thumbnail: imgEl?.src || '',
                        source: 'youtube_music'
                    }});
                }}
            }}
            return results;
        }})()
        """

        extract_result = await self._browser.execute_script(script)
        if not extract_result.success:
            return []

        results = []
        for item in extract_result.data or []:
            if item.get('title'):
                results.append(SearchResult(
                    title=item['title'],
                    artist=item['artist'],
                    url=item['url'],
                    video_id=item['videoId'],
                    thumbnail=item['thumbnail'],
                    source='youtube_music'
                ))

        return results

    async def _search_youtube(self, query: str, limit: int) -> List[SearchResult]:
        """Search regular YouTube."""
        search_url = f"https://www.youtube.com/results?search_query={urllib.parse.quote(query)}"
        
        if not self._browser:
            logger.warning("Browser not available for search")
            return []

        result = await self._browser.navigate(search_url)
        if not result.success:
            return []

        await asyncio.sleep(2)

        script = f"""
        (() => {{
            const results = [];
            const items = document.querySelectorAll('ytd-video-renderer');
            for (let i = 0; i < Math.min(items.length, {limit}); i++) {{
                const item = items[i];
                const titleEl = item.querySelector('#video-title');
                const channelEl = item.querySelector('#channel-name') || item.querySelector('.ytd-channel-name');
                const linkEl = item.querySelector('#video-title') || item.querySelector('a#thumbnail');
                const imgEl = item.querySelector('img');
                const durationEl = item.querySelector('#text') || item.querySelector('.ytd-thumbnail-overlay-time-status-renderer');
                
                if (titleEl) {{
                    results.push({{
                        title: titleEl.textContent?.trim() || '',
                        artist: channelEl?.textContent?.trim() || '',
                        url: 'https://www.youtube.com' + (linkEl?.getAttribute('href') || ''),
                        videoId: linkEl?.getAttribute('href')?.split('v=')[1]?.split('&')[0] || '',
                        thumbnail: imgEl?.src || '',
                        duration: durationEl?.textContent?.trim() || '',
                        source: 'youtube'
                    }});
                }}
            }}
            return results;
        }})()
        """

        extract_result = await self._browser.execute_script(script)
        if not extract_result.success:
            return []

        results = []
        for item in extract_result.data or []:
            if item.get('title'):
                results.append(SearchResult(
                    title=item['title'],
                    artist=item['artist'],
                    url=item['url'],
                    video_id=item['videoId'],
                    thumbnail=item['thumbnail'],
                    duration=item['duration'],
                    source='youtube'
                ))

        return results

    # --- Intelligent Matching ---

    def rank_results(self, query: str, results: List[SearchResult], 
                     media_type: MediaType = MediaType.MUSIC) -> List[SearchResult]:
        """Rank search results by relevance to query."""
        query_lower = query.lower()
        query_words = set(re.findall(r'\w+', query_lower))
        
        for result in results:
            score = 0.0
            
            # Title matching
            title_lower = result.title.lower()
            title_words = set(re.findall(r'\w+', title_lower))
            
            # Artist matching
            artist_lower = result.artist.lower()
            artist_words = set(re.findall(r'\w+', artist_lower))
            
            # Exact phrase matches
            if query_lower in title_lower:
                score += 50
            if query_lower in artist_lower:
                score += 30
            
            # Word overlap
            title_overlap = len(query_words & title_words) / max(len(query_words), 1)
            artist_overlap = len(query_words & artist_words) / max(len(query_words), 1)
            score += title_overlap * 20
            score += artist_overlap * 15
            
            # Fuzzy matching for typos
            title_ratio = SequenceMatcher(None, query_lower, title_lower).ratio()
            artist_ratio = SequenceMatcher(None, query_lower, artist_lower).ratio()
            score += max(title_ratio, artist_ratio) * 10
            
            # Prefer official/verified sources for music
            if media_type == MediaType.MUSIC:
                if any(word in title_lower for word in ['official', 'audio', 'lyrics', 'music video']):
                    score += 5
                if any(word in title_lower for word in ['cover', 'remix', 'live', 'karaoke']):
                    score -= 3
            
            result.score = score
        
        # Sort by score descending
        return sorted(results, key=lambda r: r.score, reverse=True)

    def find_best_match(self, query: str, results: List[SearchResult], 
                        media_type: MediaType = MediaType.MUSIC) -> Optional[SearchResult]:
        """Find the best matching result."""
        ranked = self.rank_results(query, results, media_type)
        if not ranked:
            return None
        
        best = ranked[0]
        
        # Check if confident enough
        if best.score < self.music_config.fuzzy_match_threshold * 100:
            return None
        
        return best

    def detect_media_type(self, query: str) -> MediaType:
        """Detect if query is for music or video."""
        query_lower = query.lower()
        
        # Explicit music indicators
        music_keywords = [
            'song', 'track', 'album', 'artist', 'playlist', 'music',
            'play.*music', 'listen to', 'put on.*music'
        ]
        
        # Explicit video indicators
        video_keywords = [
            'video', 'watch', 'youtube', 'channel', 'vlog',
            'mrbeast', 'pewdiepie', 'mkbhd', 'linus', 'trailer'
        ]
        
        music_score = sum(1 for kw in music_keywords if re.search(kw, query_lower))
        video_score = sum(1 for kw in video_keywords if re.search(kw, query_lower))
        
        # Check for "play X" pattern
        play_match = re.match(r'play\s+(.+)', query_lower)
        if play_match:
            target = play_match.group(1)
            # If target looks like a song title (has "by" or quotes)
            if ' by ' in target or '"' in target or "'" in target:
                music_score += 2
            # If target is a known creator name
            if any(name in target for name in ['mrbeast', 'pewdiepie', 'mkbhd']):
                video_score += 2
        
        if music_score > video_score:
            return MediaType.MUSIC
        elif video_score > music_score:
            return MediaType.VIDEO
        
        # Default to music for "play" commands
        if query_lower.startswith('play '):
            return MediaType.MUSIC
        
        return MediaType.UNKNOWN

    # --- Playback Control ---

    async def play(self, query: str) -> Tuple[bool, str, List[SearchResult]]:
        """
        Play music/video based on query.
        Returns: (success, message, alternative_results)
        """
        # Detect media type
        media_type = self.detect_media_type(query)
        
        # Extract actual search query from "play X"
        search_query = query
        play_match = re.match(r'play\s+(.+)', query, re.IGNORECASE)
        if play_match:
            search_query = play_match.group(1).strip()
        
        # Search
        results = await self.search(search_query, media_type)
        
        if not results:
            return False, f"No results found for '{search_query}'", []
        
        # Rank results
        ranked = self.rank_results(search_query, results, media_type)
        
        # Find best match
        best = self.find_best_match(search_query, ranked, media_type)
        
        if best and self.music_config.auto_play_first_result:
            return await self._play_result(best)
        
        # Store pending results for user selection
        self._pending_results = ranked[:5]
        
        if best and self.music_config.confirm_ambiguous:
            # Show top choices
            choices = "\n".join([
                f"{i+1}. {r.title} - {r.artist}" if r.artist else f"{i+1}. {r.title}"
                for i, r in enumerate(self._pending_results)
            ])
            return False, f"Found multiple matches for '{search_query}'. Which one?\n{choices}", self._pending_results
        
        # Auto-play best if confident
        if best:
            return await self._play_result(best)
        
        return False, f"Could not confidently match '{search_query}'", self._pending_results

    async def _play_result(self, result: SearchResult) -> Tuple[bool, str, List]:
        """Play a specific search result."""
        if not self._browser:
            return False, "Browser not available", []

        # Navigate to video/music URL
        nav_result = await self._browser.navigate(result.url)
        
        if nav_result.success:
            # Wait for player to load
            await asyncio.sleep(2)
            
            # Try to click play if needed
            await self._ensure_playing(result.source)
            
            self._state = PlaybackState(
                is_playing=True,
                current_title=result.title,
                current_artist=result.artist,
                current_url=result.url,
                source=result.source
            )
            
            return True, f"Playing: {result.title}" + (f" by {result.artist}" if result.artist else ""), []
        
        return False, f"Failed to play: {result.title}", []

    async def _ensure_playing(self, source: str) -> None:
        """Ensure player is playing (not paused)."""
        if not self._browser:
            return
        
        if source == 'youtube_music':
            # YouTube Music play button
            script = """
            (() => {
                const playBtn = document.querySelector('button[aria-label*="Play"]') || 
                                document.querySelector('ytmusic-play-button') ||
                                document.querySelector('paper-icon-button[icon="play-arrow"]');
                if (playBtn) playBtn.click();
                return true;
            })()
            """
        else:
            # YouTube play button
            script = """
            (() => {
                const video = document.querySelector('video');
                if (video && video.paused) video.play();
                return true;
            })()
            """
        await self._browser.execute_script(script)

    async def pause(self) -> Tuple[bool, str]:
        """Pause playback."""
        if not self._browser:
            return False, "Browser not available"
        
        script = """
        (() => {
            const video = document.querySelector('video');
            if (video && !video.paused) {
                video.pause();
                return true;
            }
            return false;
        })()
        """
        result = await self._browser.execute_script(script)
        if result.success and result.data:
            self._state.is_playing = False
            return True, "Paused"
        return False, "Nothing playing to pause"

    async def resume(self) -> Tuple[bool, str]:
        """Resume playback."""
        if not self._browser:
            return False, "Browser not available"
        
        script = """
        (() => {
            const video = document.querySelector('video');
            if (video && video.paused) {
                video.play();
                return true;
            }
            return false;
        })()
        """
        result = await self._browser.execute_script(script)
        if result.success and result.data:
            self._state.is_playing = True
            return True, "Resumed"
        return False, "Nothing to resume"

    async def next_track(self) -> Tuple[bool, str]:
        """Skip to next track."""
        if not self._browser:
            return False, "Browser not available"
        
        script = """
        (() => {
            const nextBtn = document.querySelector('button[aria-label*="Next"]') ||
                           document.querySelector('ytmusic-icon-button[icon="skip-next"]') ||
                           document.querySelector('.ytp-next-button');
            if (nextBtn) {
                nextBtn.click();
                return true;
            }
            return false;
        })()
        """
        result = await self._browser.execute_script(script)
        if result.success and result.data:
            await asyncio.sleep(1)
            await self._update_state()
            return True, "Next track"
        return False, "No next button found"

    async def previous_track(self) -> Tuple[bool, str]:
        """Go to previous track."""
        if not self._browser:
            return False, "Browser not available"
        
        script = """
        (() => {
            const prevBtn = document.querySelector('button[aria-label*="Previous"]') ||
                           document.querySelector('ytmusic-icon-button[icon="skip-previous"]') ||
                           document.querySelector('.ytp-prev-button');
            if (prevBtn) {
                prevBtn.click();
                return true;
            }
            return false;
        })()
        """
        result = await self._browser.execute_script(script)
        if result.success and result.data:
            await asyncio.sleep(1)
            await self._update_state()
            return True, "Previous track"
        return False, "No previous button found"

    async def set_volume(self, level: float) -> Tuple[bool, str]:
        """Set playback volume (0-100)."""
        if not self._browser:
            return False, "Browser not available"
        
        level = max(0, min(100, level)) / 100.0
        
        script = f"""
        (() => {{
            const video = document.querySelector('video');
            if (video) {{
                video.volume = {level};
                return true;
            }}
            return false;
        }})()
        """
        result = await self._browser.execute_script(script)
        if result.success and result.data:
            self._state.volume = level
            return True, f"Volume set to {int(level * 100)}%"
        return False, "Could not set volume"

    async def get_current_status(self) -> PlaybackState:
        """Get current playback status."""
        await self._update_state()
        return self._state

    async def _update_state(self) -> None:
        """Update playback state from player."""
        if not self._browser:
            return
        
        script = """
        (() => {
            const video = document.querySelector('video');
            if (!video) return null;
            
            let title = '', artist = '';
            // Try to get title from page
            const titleEl = document.querySelector('h1.title') || 
                           document.querySelector('ytmusic-player-bar .title') ||
                           document.querySelector('.ytp-title-text');
            if (titleEl) title = titleEl.textContent?.trim() || '';
            
            const artistEl = document.querySelector('ytmusic-player-bar .byline') ||
                            document.querySelector('.ytp-title-channel');
            if (artistEl) artist = artistEl.textContent?.trim() || '';
            
            return {
                playing: !video.paused,
                title: title,
                artist: artist,
                currentTime: video.currentTime,
                duration: video.duration,
                volume: video.volume
            };
        })()
        """
        result = await self._browser.execute_script(script)
        if result.success and result.data:
            data = result.data
            self._state.is_playing = data.get('playing', False)
            self._state.current_title = data.get('title', self._state.current_title)
            self._state.current_artist = data.get('artist', self._state.current_artist)
            self._state.position = data.get('currentTime', 0)
            self._state.duration = data.get('duration', 0)
            self._state.volume = data.get('volume', 1.0)

    # --- Pending Results ---

    def get_pending_results(self) -> List[SearchResult]:
        """Get pending search results for user selection."""
        return self._pending_results

    def select_pending_result(self, index: int) -> Optional[SearchResult]:
        """Select a pending result by index (0-based)."""
        if 0 <= index < len(self._pending_results):
            return self._pending_results[index]
        return None

    async def play_selected(self, index: int) -> Tuple[bool, str]:
        """Play a previously shown pending result."""
        result = self.select_pending_result(index)
        if result:
            return await self._play_result(result)
        return False, "Invalid selection"

    async def shutdown(self) -> None:
        """Shutdown music controller."""
        self._initialized = False
        logger.info("Music controller shutdown")