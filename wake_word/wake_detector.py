"""
Wake Word Detector for JARVIS.
Supports multiple wake word engines: Porcupine, openWakeWord, or simple keyword matching.
"""

import asyncio
import struct
import threading
import time
import os
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Callable, Optional, List
import numpy as np

from application.config_loader import get_config
from application.logging_setup import get_logger

logger = get_logger(__name__)


class WakeWordEngine(ABC):
    """Abstract base class for wake word engines."""

    @abstractmethod
    async def initialize(self) -> bool:
        pass

    @abstractmethod
    async def start(self, callback: Callable[[float], None]) -> None:
        pass

    @abstractmethod
    async def stop(self) -> None:
        pass

    @abstractmethod
    async def shutdown(self) -> None:
        pass

    @abstractmethod
    def process(self, audio_chunk: np.ndarray) -> Optional[float]:
        """Process audio chunk, return confidence if detected, None otherwise."""
        pass


class PorcupineWakeWord(WakeWordEngine):
    """Wake word detection using Picovoice Porcupine."""

    def __init__(self, config, wake_phrases: List[str]):
        self.config = config
        self.wake_phrases = wake_phrases
        self._handle = None
        self._running = False
        self._callback: Optional[Callable[[float], None]] = None
        self._process_thread: Optional[threading.Thread] = None
        self._audio_queue: List[np.ndarray] = []
        self._queue_lock = threading.Lock()
        self._sensitivity = config.audio.wake_word_sensitivity

    async def initialize(self) -> bool:
        try:
            import pvporcupine
            self._pvporcupine = pvporcupine
        except ImportError:
            logger.warning("pvporcupine not installed. Install with: pip install pvporcupine")
            return False

        try:
            # Create Porcupine instance with built-in keywords or custom
            # For "Hey Jarvis" and "Hello Jarvis", we need custom keyword files
            # or use built-in ones that approximate
            keywords = []
            keyword_paths = []
            
            # Check for custom keyword files
            keyword_dir = Path(__file__).parent / 'keywords'
            for phrase in self.wake_phrases:
                custom_path = keyword_dir / f"{phrase.replace(' ', '_')}_mac.ppn"
                if custom_path.exists():
                    keyword_paths.append(str(custom_path))
                else:
                    # Use closest built-in
                    if 'jarvis' in phrase.lower():
                        keywords.append('jarvis')
                    elif 'hey' in phrase.lower():
                        keywords.append('hey google')
                    elif 'hello' in phrase.lower():
                        keywords.append('alexa')

            access_key = self.config.security.get('porcupine_access_key', '')
            if not access_key:
                logger.warning("Porcupine access key not configured. Get free key from picovoice.ai")
                return False

            self._handle = self._pvporcupine.create(
                access_key=access_key,
                keywords=keywords if keywords else None,
                keyword_paths=keyword_paths if keyword_paths else None,
                sensitivities=[self._sensitivity] * (len(keywords) + len(keyword_paths))
            )
            
            logger.info(f"Porcupine initialized with frame length: {self._handle.frame_length}")
            return True

        except Exception as e:
            logger.error(f"Failed to initialize Porcupine: {e}")
            return False

    async def start(self, callback: Callable[[float], None]) -> None:
        self._callback = callback
        self._running = True
        self._process_thread = threading.Thread(target=self._process_loop, daemon=True)
        self._process_thread.start()
        logger.info("Porcupine wake word detection started")

    async def stop(self) -> None:
        self._running = False
        if self._process_thread:
            self._process_thread.join(timeout=1.0)
        logger.info("Porcupine wake word detection stopped")

    async def shutdown(self) -> None:
        await self.stop()
        if self._handle:
            self._handle.delete()
            self._handle = None

    def process(self, audio_chunk: np.ndarray) -> Optional[float]:
        """Add audio to processing queue."""
        with self._queue_lock:
            self._audio_queue.append(audio_chunk.copy())
        return None  # Processed in background thread

    def _process_loop(self) -> None:
        """Background processing loop."""
        frame_length = self._handle.frame_length
        buffer = np.array([], dtype=np.int16)

        while self._running:
            with self._queue_lock:
                if self._audio_queue:
                    chunk = self._audio_queue.pop(0)
                    # Convert float32 [-1, 1] to int16
                    chunk_int16 = (chunk * 32767).astype(np.int16)
                    buffer = np.concatenate([buffer, chunk_int16])
                else:
                    time.sleep(0.01)
                    continue

            # Process complete frames
            while len(buffer) >= frame_length:
                frame = buffer[:frame_length]
                buffer = buffer[frame_length:]

                try:
                    keyword_index = self._handle.process(frame)
                    if keyword_index >= 0:
                        confidence = 1.0  # Porcupine doesn't give confidence
                        if self._callback:
                            self._callback(confidence)
                except Exception as e:
                    logger.error(f"Porcupine process error: {e}")


class OpenWakeWordEngine(WakeWordEngine):
    """Wake word detection using openWakeWord (open source)."""

    def __init__(self, config, wake_phrases: List[str]):
        self.config = config
        self.wake_phrases = wake_phrases
        self._model = None
        self._running = False
        self._callback: Optional[Callable[[float], None]] = None
        self._process_thread: Optional[threading.Thread] = None
        self._audio_queue: List[np.ndarray] = []
        self._queue_lock = threading.Lock()

    async def initialize(self) -> bool:
        try:
            import openwakeword
            from openwakeword.model import Model
            self._openwakeword = openwakeword
            self._Model = Model
        except ImportError:
            logger.warning("openwakeword not installed. Install with: pip install openwakeword")
            return False

        try:
            # Load pre-trained models
            # openWakeWord has built-in "hey_jarvis", "alexa", "hey_google", etc.
            model_paths = []
            for phrase in self.wake_phrases:
                if 'jarvis' in phrase.lower():
                    model_paths.append('hey_jarvis')
                elif 'hey' in phrase.lower():
                    model_paths.append('hey_google')
                elif 'hello' in phrase.lower():
                    model_paths.append('alexa')

            self._model = self._Model(
                wakeword_models=model_paths,
                inference_framework='onnx',  # or 'tflite'
                enable_speex_noise_suppression=True
            )
            
            logger.info(f"openWakeWord initialized with models: {model_paths}")
            return True

        except Exception as e:
            logger.error(f"Failed to initialize openWakeWord: {e}")
            return False

    async def start(self, callback: Callable[[float], None]) -> None:
        self._callback = callback
        self._running = True
        self._process_thread = threading.Thread(target=self._process_loop, daemon=True)
        self._process_thread.start()
        logger.info("openWakeWord detection started")

    async def stop(self) -> None:
        self._running = False
        if self._process_thread:
            self._process_thread.join(timeout=1.0)
        logger.info("openWakeWord detection stopped")

    async def shutdown(self) -> None:
        await self.stop()
        if self._model:
            self._model = None

    def process(self, audio_chunk: np.ndarray) -> Optional[float]:
        with self._queue_lock:
            self._audio_queue.append(audio_chunk.copy())
        return None

    def _process_loop(self) -> None:
        while self._running:
            with self._queue_lock:
                if self._audio_queue:
                    chunk = self._audio_queue.pop(0)
                else:
                    time.sleep(0.01)
                    continue

            try:
                # openWakeWord expects 16kHz, 16-bit mono
                chunk_int16 = (chunk * 32767).astype(np.int16)
                prediction = self._model.predict(chunk_int16)
                
                for model_name, score in prediction.items():
                    if score > self.config.audio.wake_word_sensitivity:
                        if self._callback:
                            self._callback(float(score))
                        break
            except Exception as e:
                logger.error(f"openWakeWord process error: {e}")


class SimpleKeywordDetector(WakeWordEngine):
    """Simple keyword detector using energy-based detection (fallback, no external deps)."""

    def __init__(self, config, wake_phrases: List[str]):
        self.config = config
        self.wake_phrases = [p.lower() for p in wake_phrases]
        self._running = False
        self._callback: Optional[Callable[[float], None]] = None
        self._process_thread: Optional[threading.Thread] = None
        self._audio_buffer: List[np.ndarray] = []
        self._buffer_lock = threading.Lock()
        self._last_detection = 0
        self._cooldown = 2.0  # seconds

    async def initialize(self) -> bool:
        # Simple energy-based detector - no external dependencies needed
        logger.info("Simple keyword detector initialized (energy-based, no external deps)")
        return True

    async def start(self, callback: Callable[[float], None]) -> None:
        self._callback = callback
        self._running = True
        self._process_thread = threading.Thread(target=self._process_loop, daemon=True)
        self._process_thread.start()
        logger.info("Simple keyword detection started")

    async def stop(self) -> None:
        self._running = False
        if self._process_thread:
            self._process_thread.join(timeout=1.0)
        logger.info("Simple keyword detection stopped")

    async def shutdown(self) -> None:
        await self.stop()

    def process(self, audio_chunk: np.ndarray) -> Optional[float]:
        with self._buffer_lock:
            self._audio_buffer.append(audio_chunk.copy())
            # Keep only last ~3 seconds
            max_samples = 3 * 16000
            total_samples = sum(len(c) for c in self._audio_buffer)
            while total_samples > max_samples and self._audio_buffer:
                removed = self._audio_buffer.pop(0)
                total_samples -= len(removed)
        return None

    def _process_loop(self) -> None:
        """Energy-based wake word detection (no external dependencies)."""
        sample_rate = 16000
        chunk_size = 1024
        # Energy threshold for wake word detection
        energy_threshold = 0.02
        # Minimum duration of high energy to trigger (seconds)
        min_trigger_duration = 0.3
        # Cooldown between triggers
        cooldown = 2.0
        
        energy_buffer = []
        trigger_start = None
        last_trigger = 0

        while self._running:
            with self._buffer_lock:
                if not self._audio_buffer:
                    time.sleep(0.05)
                    continue
                
                # Concatenate buffer
                audio_data = np.concatenate(self._audio_buffer)
                self._audio_buffer.clear()

            # Calculate RMS energy
            rms = np.sqrt(np.mean(audio_data ** 2))
            energy_buffer.append(rms)
            
            # Keep only last ~2 seconds of energy readings
            max_buffer = int(2.0 * sample_rate / 1024)
            if len(energy_buffer) > max_buffer:
                energy_buffer.pop(0)
            
            current_time = time.time()
            
            # Check for energy spike (potential wake word)
            if rms > energy_threshold:
                if trigger_start is None:
                    trigger_start = current_time
                elif current_time - trigger_start >= min_trigger_duration:
                    # Sustained energy - potential wake word
                    if current_time - last_trigger > cooldown:
                        last_trigger = current_time
                        trigger_start = None
                        if self._callback:
                            self._callback(0.7)  # Energy-based confidence
            else:
                trigger_start = None
            
            time.sleep(0.05)  # Don't hammer CPU


class WakeWordDetector:
    """Main wake word detector that manages the selected engine."""

    def __init__(self, config=None):
        self.config = config or get_config()
        self.wake_phrases = self.config.assistant.wake_phrases
        self._engine: Optional[WakeWordEngine] = None
        self._initialized = False

    async def initialize(self) -> bool:
        """Initialize the best available wake word engine."""
        # Try engines in order of preference
        engines_to_try = [
            ('porcupine', PorcupineWakeWord),
            ('openwakeword', OpenWakeWordEngine),
            ('simple', SimpleKeywordDetector),
        ]

        for name, engine_class in engines_to_try:
            logger.info(f"Trying wake word engine: {name}")
            engine = engine_class(self.config, self.wake_phrases)
            if await engine.initialize():
                self._engine = engine
                self._initialized = True
                logger.info(f"Wake word engine initialized: {name}")
                return True
            else:
                logger.warning(f"Wake word engine {name} unavailable, trying next...")

        logger.error("No wake word engine could be initialized")
        return False

    async def start(self, callback: Callable[[float], None]) -> None:
        if self._engine:
            await self._engine.start(callback)

    async def stop(self) -> None:
        if self._engine:
            await self._engine.stop()

    async def shutdown(self) -> None:
        if self._engine:
            await self._engine.shutdown()
        self._engine = None
        self._initialized = False

    def process(self, audio_chunk: np.ndarray) -> Optional[float]:
        if self._engine:
            return self._engine.process(audio_chunk)
        return None