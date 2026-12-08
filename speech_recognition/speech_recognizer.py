"""
Speech Recognizer for JARVIS.
Uses faster-whisper for local, fast speech-to-text transcription.
"""

import asyncio
import io
import wave
from pathlib import Path
from typing import Optional, List
import numpy as np

from application.config_loader import get_config
from application.logging_setup import get_logger

logger = get_logger(__name__)


class SpeechRecognizer:
    """Local speech-to-text using faster-whisper."""

    def __init__(self, config=None):
        self.config = config or get_config()
        self.sr_config = self.config.speech_recognition
        self._model = None
        self._initialized = False

    async def initialize(self) -> bool:
        """Initialize the Whisper model."""
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            logger.error("faster-whisper not installed. Install with: pip install faster-whisper")
            return False

        try:
            # Determine device
            device = self.sr_config.device
            if device == "auto":
                # Prefer MPS on Apple Silicon, then CUDA, then CPU
                try:
                    import torch
                    if torch.backends.mps.is_available():
                        device = "mps"
                    elif torch.cuda.is_available():
                        device = "cuda"
                    else:
                        device = "cpu"
                except ImportError:
                    device = "cpu"

            compute_type = self.sr_config.compute_type
            if device == "cpu":
                compute_type = "int8"  # Faster on CPU
            elif device == "mps":
                compute_type = "float16"  # MPS supports float16

            logger.info(f"Loading Whisper model: {self.sr_config.model_size} on {device} ({compute_type})")

            # Run model loading in thread pool to avoid blocking
            loop = asyncio.get_event_loop()
            self._model = await loop.run_in_executor(
                None,
                lambda: WhisperModel(
                    self.sr_config.model_size,
                    device=device,
                    compute_type=compute_type,
                    download_root=str(Path.home() / '.cache' / 'whisper')
                )
            )

            self._initialized = True
            logger.info("Speech recognizer initialized successfully")
            return True

        except Exception as e:
            logger.exception(f"Failed to initialize speech recognizer: {e}")
            return False

    async def transcribe(self, audio_data: np.ndarray, language: Optional[str] = None) -> Optional[str]:
        """
        Transcribe audio data to text.
        
        Args:
            audio_data: Float32 numpy array, 16kHz mono
            language: Language code (e.g., 'en'), None for auto-detect
        
        Returns:
            Transcribed text or None if failed
        """
        if not self._initialized or self._model is None:
            logger.error("Speech recognizer not initialized")
            return None

        if len(audio_data) == 0:
            return None

        try:
            # Ensure audio is float32 in range [-1, 1]
            if audio_data.dtype != np.float32:
                audio_data = audio_data.astype(np.float32)
            
            # Normalize if needed
            max_val = np.max(np.abs(audio_data))
            if max_val > 1.0:
                audio_data = audio_data / max_val
            elif max_val < 0.01:
                # Too quiet
                logger.debug("Audio too quiet, skipping transcription")
                return None

            lang = language or self.sr_config.language

            # Run transcription in thread pool
            loop = asyncio.get_event_loop()
            segments, info = await loop.run_in_executor(
                None,
                lambda: self._model.transcribe(
                    audio_data,
                    language=lang if lang != 'auto' else None,
                    beam_size=5,
                    vad_filter=True,
                    vad_parameters=dict(min_silence_duration_ms=500),
                    without_timestamps=True
                )
            )

            # Collect text from segments
            text_parts = []
            for segment in segments:
                text_parts.append(segment.text.strip())
            
            full_text = " ".join(text_parts).strip()
            
            if full_text:
                logger.debug(f"Transcribed ({info.language}, {info.language_probability:.2f}): {full_text}")
            
            return full_text if full_text else None

        except Exception as e:
            logger.error(f"Transcription error: {e}")
            return None

    async def transcribe_file(self, file_path: str, language: Optional[str] = None) -> Optional[str]:
        """Transcribe an audio file."""
        if not self._initialized:
            return None

        try:
            lang = language or self.sr_config.language
            loop = asyncio.get_event_loop()
            segments, info = await loop.run_in_executor(
                None,
                lambda: self._model.transcribe(
                    file_path,
                    language=lang if lang != 'auto' else None,
                    beam_size=5,
                    vad_filter=True
                )
            )

            text_parts = [seg.text.strip() for seg in segments]
            return " ".join(text_parts).strip()

        except Exception as e:
            logger.error(f"File transcription error: {e}")
            return None

    def is_available(self) -> bool:
        return self._initialized and self._model is not None

    async def shutdown(self) -> None:
        """Clean up resources."""
        self._model = None
        self._initialized = False
        logger.info("Speech recognizer shutdown")


class SpeechRecognitionFallback:
    """Fallback speech recognition using speech_recognition library."""

    def __init__(self, config=None):
        self.config = config or get_config()
        self._recognizer = None
        self._initialized = False

    async def initialize(self) -> bool:
        try:
            import speech_recognition as sr
            self._sr = sr
            self._recognizer = sr.Recognizer()
            self._recognizer.energy_threshold = 300
            self._recognizer.dynamic_energy_threshold = True
            self._initialized = True
            logger.info("Fallback speech recognition initialized")
            return True
        except ImportError:
            logger.warning("speech_recognition not available for fallback")
            return False

    async def transcribe(self, audio_data: np.ndarray) -> Optional[str]:
        if not self._initialized:
            return None

        import io
        try:
            # Convert to WAV in memory
            wav_buffer = io.BytesIO()
            with wave.open(wav_buffer, 'wb') as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(16000)
                wf.writeframes((audio_data * 32767).astype(np.int16).tobytes())
            wav_buffer.seek(0)

            with self._sr.AudioFile(wav_buffer) as source:
                audio = self._recognizer.record(source)

            # Try Google first (requires internet), then offline
            try:
                text = self._recognizer.recognize_google(audio)
                return text
            except self._sr.UnknownValueError:
                return None
            except self._sr.RequestError:
                # Try offline with pocketsphinx if available
                try:
                    text = self._recognizer.recognize_sphinx(audio)
                    return text
                except:
                    return None

        except Exception as e:
            logger.error(f"Fallback transcription error: {e}")
            return None

    async def shutdown(self) -> None:
        self._initialized = False