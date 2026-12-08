"""
Voice Manager for JARVIS.
Coordinates wake word detection, speech-to-text, and text-to-speech.
Manages audio pipeline with proper microphone handling.
"""

import asyncio
import threading
import time
from collections import deque
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Callable, Optional, Deque
import numpy as np

from application.config_loader import get_config
from application.logging_setup import get_logger

logger = get_logger(__name__)


class VoiceState(Enum):
    """Current state of the voice system."""
    IDLE = "idle"
    WAKE_WORD_DETECTED = "wake_word_detected"
    LISTENING = "listening"
    PROCESSING = "processing"
    SPEAKING = "speaking"
    FOLLOWUP_LISTENING = "followup_listening"
    ERROR = "error"


@dataclass
class AudioConfig:
    sample_rate: int = 16000
    channels: int = 1
    chunk_size: int = 1024
    vad_threshold: float = 0.5
    silence_duration: float = 1.5
    wake_word_sensitivity: float = 0.7


class VoiceManager:
    """Main voice subsystem coordinator."""

    def __init__(self, config=None):
        self.config = config or get_config()
        self.audio_config = AudioConfig(
            sample_rate=self.config.audio.sample_rate,
            channels=self.config.audio.channels,
            chunk_size=self.config.audio.chunk_size,
            vad_threshold=self.config.audio.vad_threshold,
            silence_duration=self.config.audio.silence_duration,
            wake_word_sensitivity=self.config.audio.wake_word_sensitivity,
        )
        self.state = VoiceState.IDLE
        self._state_lock = threading.RLock()
        self._callbacks = {
            'on_wake_word': [],
            'on_speech_start': [],
            'on_speech_end': [],
            'on_transcription': [],
            'on_state_change': [],
            'on_error': [],
        }
        self._running = False
        self._audio_thread: Optional[threading.Thread] = None
        self._audio_queue: Deque[np.ndarray] = deque(maxlen=100)
        self._wake_word_detector = None
        self._speech_recognizer = None
        self._speech_synthesizer = None
        self._vad = None
        self._followup_timer: Optional[threading.Timer] = None
        self._is_speaking = False
        self._microphone_stream = None

    def add_callback(self, event: str, callback: Callable) -> None:
        """Register a callback for voice events."""
        if event in self._callbacks:
            self._callbacks[event].append(callback)

    def _emit(self, event: str, *args, **kwargs) -> None:
        """Emit event to all registered callbacks."""
        for callback in self._callbacks.get(event, []):
            try:
                callback(*args, **kwargs)
            except Exception as e:
                logger.error(f"Callback error for {event}: {e}")

    def _set_state(self, new_state: VoiceState) -> None:
        """Thread-safe state change with notification."""
        with self._state_lock:
            if self.state != new_state:
                old_state = self.state
                self.state = new_state
                logger.debug(f"Voice state: {old_state.value} -> {new_state.value}")
                self._emit('on_state_change', old_state, new_state)

    @property
    def is_listening(self) -> bool:
        return self.state in (VoiceState.LISTENING, VoiceState.FOLLOWUP_LISTENING, VoiceState.WAKE_WORD_DETECTED)

    @property
    def is_processing(self) -> bool:
        return self.state == VoiceState.PROCESSING

    @property
    def is_speaking(self) -> bool:
        return self.state == VoiceState.SPEAKING

    async def initialize(self) -> bool:
        """Initialize all voice components."""
        try:
            # Initialize wake word detector
            from wake_word.wake_detector import WakeWordDetector
            self._wake_word_detector = WakeWordDetector(self.config)
            await self._wake_word_detector.initialize()

            # Initialize speech recognizer
            from speech_recognition.speech_recognizer import SpeechRecognizer
            self._speech_recognizer = SpeechRecognizer(self.config)
            await self._speech_recognizer.initialize()

            # Initialize speech synthesizer
            from speech_synthesis.speech_synthesizer import SpeechSynthesizer
            self._speech_synthesizer = SpeechSynthesizer(self.config)
            await self._speech_synthesizer.initialize()

            # Initialize VAD
            from voice.vad import VoiceActivityDetector
            self._vad = VoiceActivityDetector(self.audio_config)

            logger.info("Voice manager initialized successfully")
            return True

        except Exception as e:
            logger.exception(f"Failed to initialize voice manager: {e}")
            return False

    async def start_listening(self) -> None:
        """Start the voice listening loop."""
        if self._running:
            return

        self._running = True
        self._set_state(VoiceState.IDLE)

        # Start audio capture thread
        self._audio_thread = threading.Thread(target=self._audio_capture_loop, daemon=True)
        self._audio_thread.start()

        # Start wake word detection
        await self._wake_word_detector.start(self._on_wake_word_detected)

        logger.info("Voice listening started")

    async def stop_listening(self) -> None:
        """Stop the voice listening loop."""
        self._running = False

        if self._wake_word_detector:
            await self._wake_word_detector.stop()

        if self._audio_thread and self._audio_thread.is_alive():
            self._audio_thread.join(timeout=2.0)

        self._cancel_followup_timer()
        logger.info("Voice listening stopped")

    def _audio_capture_loop(self) -> None:
        """Main audio capture loop running in separate thread."""
        import sounddevice as sd

        try:
            with sd.InputStream(
                samplerate=self.audio_config.sample_rate,
                channels=self.audio_config.channels,
                blocksize=self.audio_config.chunk_size,
                dtype='float32',
                device=self.config.audio.input_device,
            ) as stream:
                self._microphone_stream = stream
                logger.debug("Audio input stream opened")

                while self._running:
                    # Skip capturing if we're speaking (echo cancellation)
                    if self._is_speaking:
                        time.sleep(0.05)
                        continue

                    # Read audio chunk
                    audio_data, overflowed = stream.read(self.audio_config.chunk_size)
                    if overflowed:
                        logger.warning("Audio buffer overflow")

                    audio_chunk = audio_data[:, 0] if audio_data.ndim > 1 else audio_data

                    # Process through VAD
                    if self._vad:
                        is_speech = self._vad.process(audio_chunk)
                        if is_speech and self.state == VoiceState.IDLE:
                            # Potential speech detected, queue for wake word
                            self._audio_queue.append(audio_chunk.copy())
                        elif is_speech and self.is_listening:
                            # Active listening, queue for STT
                            self._audio_queue.append(audio_chunk.copy())

                    # Small sleep to prevent CPU spinning
                    time.sleep(0.01)

        except Exception as e:
            logger.exception(f"Audio capture error: {e}")
            self._emit('on_error', e)
            self._set_state(VoiceState.ERROR)

    def _on_wake_word_detected(self, confidence: float) -> None:
        """Callback when wake word is detected."""
        logger.info(f"Wake word detected (confidence: {confidence:.2f})")
        self._set_state(VoiceState.WAKE_WORD_DETECTED)
        self._emit('on_wake_word', confidence)

        # Play acknowledgment sound/response
        asyncio.run_coroutine_threadsafe(
            self._handle_wake_word(),
            asyncio.get_event_loop()
        )

    async def _handle_wake_word(self) -> None:
        """Handle wake word - respond and start listening for command."""
        # Brief acknowledgment
        await self.speak("Yes?")
        
        # Start active listening for command
        self._set_state(VoiceState.LISTENING)
        self._emit('on_speech_start')
        
        # Collect audio until silence
        audio_buffer = await self._collect_utterance()
        
        if audio_buffer is not None and len(audio_buffer) > 0:
            self._set_state(VoiceState.PROCESSING)
            self._emit('on_speech_end')
            
            # Transcribe
            text = await self._speech_recognizer.transcribe(audio_buffer)
            
            if text:
                logger.info(f"Transcribed: {text}")
                self._emit('on_transcription', text)
            else:
                logger.warning("Transcription empty")
                await self.speak("I didn't catch that.")
                self._start_followup_listening()
        else:
            logger.warning("No audio captured")
            await self.speak("I didn't hear anything.")
            self._start_followup_listening()

    async def _collect_utterance(self) -> Optional[np.ndarray]:
        """Collect audio until silence detected."""
        chunks = []
        silence_chunks = 0
        max_silence_chunks = int(self.audio_config.silence_duration * 
                                 self.audio_config.sample_rate / self.audio_config.chunk_size)
        min_chunks = int(0.5 * self.audio_config.sample_rate / self.audio_config.chunk_size)  # Min 0.5s
        
        timeout = time.time() + 10  # 10 second max utterance
        
        while self._running and time.time() < timeout:
            if self._audio_queue:
                chunk = self._audio_queue.popleft()
                chunks.append(chunk)
                
                # Check VAD
                if self._vad and self._vad.process(chunk):
                    silence_chunks = 0
                else:
                    silence_chunks += 1
                
                # Check for end of utterance
                if len(chunks) >= min_chunks and silence_chunks >= max_silence_chunks:
                    break
            else:
                await asyncio.sleep(0.05)
        
        if chunks:
            return np.concatenate(chunks)
        return None

    def _start_followup_listening(self) -> None:
        """Start follow-up listening window after response."""
        self._cancel_followup_timer()
        self._set_state(VoiceState.FOLLOWUP_LISTENING)
        
        timeout = self.config.assistant.followup_timeout
        self._followup_timer = threading.Timer(timeout, self._followup_expired)
        self._followup_timer.daemon = True
        self._followup_timer.start()
        
        logger.debug(f"Follow-up listening started ({timeout}s)")

    def _followup_expired(self) -> None:
        """Called when follow-up listening window expires."""
        logger.debug("Follow-up listening expired")
        if self.state == VoiceState.FOLLOWUP_LISTENING:
            self._set_state(VoiceState.IDLE)

    def _cancel_followup_timer(self) -> None:
        """Cancel the follow-up timer if active."""
        if self._followup_timer:
            self._followup_timer.cancel()
            self._followup_timer = None

    async def speak(self, text: str, wait: bool = True) -> bool:
        """Speak text using TTS."""
        if not text:
            return False

        logger.info(f"Speaking: {text[:100]}...")
        self._is_speaking = True
        self._set_state(VoiceState.SPEAKING)
        self._cancel_followup_timer()

        try:
            success = await self._speech_synthesizer.speak(text)
            
            if wait:
                # Wait for speech to complete
                while self._speech_synthesizer.is_speaking:
                    await asyncio.sleep(0.1)
            
            return success
        except Exception as e:
            logger.error(f"TTS error: {e}")
            return False
        finally:
            self._is_speaking = False
            # Resume appropriate listening state
            if self.state == VoiceState.SPEAKING:
                self._start_followup_listening()

    async def stop_speaking(self) -> None:
        """Stop current speech."""
        if self._speech_synthesizer:
            await self._speech_synthesizer.stop()
        self._is_speaking = False

    def handle_interruption(self) -> None:
        """Handle user interruption during speech."""
        logger.info("Speech interrupted by user")
        asyncio.run_coroutine_threadsafe(self.stop_speaking(), asyncio.get_event_loop())
        self._set_state(VoiceState.LISTENING)
        self._emit('on_speech_start')

    async def process_text_command(self, text: str) -> Optional[str]:
        """Process a text command directly (bypassing wake word)."""
        self._set_state(VoiceState.PROCESSING)
        self._emit('on_transcription', text)
        # This would integrate with intent engine - placeholder
        return text

    async def shutdown(self) -> None:
        """Shutdown voice subsystem."""
        logger.info("Shutting down voice manager...")
        await self.stop_listening()
        
        if self._speech_synthesizer:
            await self._speech_synthesizer.shutdown()
        
        if self._wake_word_detector:
            await self._wake_word_detector.shutdown()
        
        if self._speech_recognizer:
            await self._speech_recognizer.shutdown()

        logger.info("Voice manager shutdown complete")