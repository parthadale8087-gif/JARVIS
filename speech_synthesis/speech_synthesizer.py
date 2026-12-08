"""
Speech Synthesizer for JARVIS.
Supports Kokoro TTS (local, high-quality), macOS say command, and pyttsx3 as fallbacks.
"""

import asyncio
import subprocess
import tempfile
import threading
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional, List
import numpy as np

from application.config_loader import get_config
from application.logging_setup import get_logger

logger = get_logger(__name__)


class TTSEngine(ABC):
    """Abstract base class for TTS engines."""

    @abstractmethod
    async def initialize(self) -> bool:
        pass

    @abstractmethod
    async def speak(self, text: str) -> bool:
        pass

    @abstractmethod
    async def stop(self) -> None:
        pass

    @abstractmethod
    async def shutdown(self) -> None:
        pass

    @property
    @abstractmethod
    def is_speaking(self) -> bool:
        pass

    @property
    @abstractmethod
    def available_voices(self) -> List[str]:
        pass


class KokoroTTS(TTSEngine):
    """Kokoro TTS - Local, high-quality neural TTS."""

    def __init__(self, config):
        self.config = config
        self.tts_config = config.speech_synthesis
        self._model = None
        self._voice = self.tts_config.voice
        self._speed = self.tts_config.speed
        self._volume = self.tts_config.volume
        self._initialized = False
        self._speaking = False
        self._stop_requested = False
        self._playback_thread: Optional[threading.Thread] = None

    async def initialize(self) -> bool:
        try:
            from kokoro import KPipeline
            import torch
        except ImportError:
            logger.warning("Kokoro not installed. Install with: pip install kokoro")
            return False

        try:
            # Initialize pipeline
            lang_code = 'a'  # American English
            self._pipeline = KPipeline(lang_code=lang_code)
            
            # Check if voice is available
            available_voices = self._get_available_voices()
            if self._voice not in available_voices:
                logger.warning(f"Voice '{self._voice}' not found, using first available: {available_voices[0]}")
                self._voice = available_voices[0]

            self._initialized = True
            logger.info(f"Kokoro TTS initialized with voice: {self._voice}")
            return True

        except Exception as e:
            logger.error(f"Failed to initialize Kokoro TTS: {e}")
            return False

    def _get_available_voices(self) -> List[str]:
        """Get list of available Kokoro voices."""
        # Kokoro voices: af_heart, af_bella, af_nicole, af_aoede, af_kore, 
        # am_michael, am_fenrir, am_puck, am_echo, am_eric, am_liam, am_onyx
        return [
            'af_heart', 'af_bella', 'af_nicole', 'af_aoede', 'af_kore',
            'am_michael', 'am_fenrir', 'am_puck', 'am_echo', 'am_eric', 'am_liam', 'am_onyx'
        ]

    async def speak(self, text: str) -> bool:
        if not self._initialized:
            return False

        if self._speaking:
            await self.stop()

        self._speaking = True
        self._stop_requested = False

        try:
            # Generate audio in thread pool
            loop = asyncio.get_event_loop()
            audio_chunks = await loop.run_in_executor(
                None,
                self._generate_audio,
                text
            )

            if not audio_chunks:
                return False

            # Concatenate chunks
            full_audio = np.concatenate(audio_chunks)
            
            # Play audio
            await self._play_audio(full_audio)
            return True

        except Exception as e:
            logger.error(f"Kokoro TTS error: {e}")
            return False
        finally:
            self._speaking = False

    def _generate_audio(self, text: str) -> List[np.ndarray]:
        """Generate audio chunks from text."""
        chunks = []
        generator = self._pipeline(text, voice=self._voice, speed=self._speed)
        
        for _, _, audio in generator:
            if self._stop_requested:
                break
            # audio is already float32 numpy array at 24kHz
            chunks.append(audio)
        
        return chunks

    async def _play_audio(self, audio: np.ndarray) -> None:
        """Play audio using sounddevice."""
        import sounddevice as sd
        
        # Kokoro outputs at 24kHz
        sample_rate = 24000
        
        # Apply volume
        audio = audio * self._volume
        
        # Play and wait
        def play_callback():
            sd.play(audio, samplerate=sample_rate, device=self.config.audio.output_device)
            sd.wait()

        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, play_callback)

    async def stop(self) -> None:
        self._stop_requested = True
        import sounddevice as sd
        sd.stop()
        self._speaking = False

    async def shutdown(self) -> None:
        await self.stop()
        self._model = None
        self._initialized = False

    @property
    def is_speaking(self) -> bool:
        return self._speaking

    @property
    def available_voices(self) -> List[str]:
        return self._get_available_voices()


class MacOSTTS(TTSEngine):
    """macOS built-in 'say' command TTS."""

    def __init__(self, config):
        self.config = config
        self.tts_config = config.speech_synthesis
        self._voice = self.tts_config.voice
        self._rate = int(self.tts_config.speed * 200)  # words per minute
        self._volume = self.tts_config.volume
        self._initialized = False
        self._speaking = False
        self._process: Optional[subprocess.Popen] = None

    async def initialize(self) -> bool:
        # Check if say command exists
        try:
            result = subprocess.run(['which', 'say'], capture_output=True)
            if result.returncode == 0:
                self._initialized = True
                logger.info("macOS 'say' TTS initialized")
                return True
        except Exception:
            pass
        return False

    async def speak(self, text: str) -> bool:
        if not self._initialized:
            return False

        if self._speaking:
            await self.stop()

        self._speaking = True

        try:
            # Use say command with voice and rate
            cmd = ['say', '-v', self._voice, '-r', str(self._rate), text]
            
            self._process = subprocess.Popen(cmd)
            
            # Wait for completion
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, self._process.wait)
            
            return self._process.returncode == 0

        except Exception as e:
            logger.error(f"macOS TTS error: {e}")
            return False
        finally:
            self._speaking = False
            self._process = None

    async def stop(self) -> None:
        if self._process:
            self._process.terminate()
            try:
                self._process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self._process.kill()
            self._process = None
        self._speaking = False

    async def shutdown(self) -> None:
        await self.stop()
        self._initialized = False

    @property
    def is_speaking(self) -> bool:
        return self._speaking

    @property
    def available_voices(self) -> List[str]:
        try:
            result = subprocess.run(['say', '-v', '?'], capture_output=True, text=True)
            voices = []
            for line in result.stdout.strip().split('\n'):
                if line:
                    voice_name = line.split()[0]
                    voices.append(voice_name)
            return voices
        except Exception:
            return ['Samantha', 'Alex', 'Victoria', 'Fred']


class Pyttsx3TTS(TTSEngine):
    """pyttsx3 TTS fallback."""

    def __init__(self, config):
        self.config = config
        self.tts_config = config.speech_synthesis
        self._engine = None
        self._initialized = False
        self._speaking = False
        self._stop_requested = False

    async def initialize(self) -> bool:
        try:
            import pyttsx3
            self._engine = pyttsx3.init()
            self._engine.setProperty('rate', int(self.tts_config.speed * 200))
            self._engine.setProperty('volume', self.tts_config.volume)
            self._initialized = True
            logger.info("pyttsx3 TTS initialized")
            return True
        except ImportError:
            logger.warning("pyttsx3 not installed. Install with: pip install pyttsx3")
            return False
        except Exception as e:
            logger.error(f"pyttsx3 initialization error: {e}")
            return False

    async def speak(self, text: str) -> bool:
        if not self._initialized:
            return False

        if self._speaking:
            await self.stop()

        self._speaking = True
        self._stop_requested = False

        try:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, self._speak_blocking, text)
            return True
        except Exception as e:
            logger.error(f"pyttsx3 speak error: {e}")
            return False
        finally:
            self._speaking = False

    def _speak_blocking(self, text: str) -> None:
        self._engine.say(text)
        self._engine.runAndWait()

    async def stop(self) -> None:
        if self._engine:
            self._engine.stop()
        self._speaking = False

    async def shutdown(self) -> None:
        await self.stop()
        if self._engine:
            try:
                self._engine.stop()
            except:
                pass
        self._initialized = False

    @property
    def is_speaking(self) -> bool:
        return self._speaking

    @property
    def available_voices(self) -> List[str]:
        if self._engine:
            voices = self._engine.getProperty('voices')
            return [v.id for v in voices] if voices else []
        return []


class SpeechSynthesizer:
    """Main speech synthesizer that manages TTS engines."""

    def __init__(self, config=None):
        self.config = config or get_config()
        self.tts_config = self.config.speech_synthesis
        self._engine: Optional[TTSEngine] = None
        self._initialized = False

    async def initialize(self) -> bool:
        """Initialize the best available TTS engine."""
        engines_to_try = [
            ('kokoro', KokoroTTS),
            ('macos', MacOSTTS),
            ('pyttsx3', Pyttsx3TTS),
        ]

        for name, engine_class in engines_to_try:
            logger.info(f"Trying TTS engine: {name}")
            engine = engine_class(self.config)
            if await engine.initialize():
                self._engine = engine
                self._initialized = True
                logger.info(f"TTS engine initialized: {name}")
                logger.info(f"Available voices: {engine.available_voices}")
                return True
            else:
                logger.warning(f"TTS engine {name} unavailable, trying next...")

        logger.error("No TTS engine could be initialized")
        return False

    async def speak(self, text: str) -> bool:
        if self._engine:
            return await self._engine.speak(text)
        return False

    async def stop(self) -> None:
        if self._engine:
            await self._engine.stop()

    async def shutdown(self) -> None:
        if self._engine:
            await self._engine.shutdown()
        self._engine = None
        self._initialized = False

    @property
    def is_speaking(self) -> bool:
        return self._engine.is_speaking if self._engine else False

    def set_voice(self, voice: str) -> bool:
        if self._engine and voice in self._engine.available_voices:
            self._engine._voice = voice
            return True
        return False

    def set_speed(self, speed: float) -> bool:
        if self._engine:
            self._engine._speed = speed
            return True
        return False

    def set_volume(self, volume: float) -> bool:
        if self._engine:
            self._engine._volume = max(0.0, min(1.0, volume))
            return True
        return False