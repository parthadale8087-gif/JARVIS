"""
Voice Activity Detection for JARVIS.
Uses Silero VAD (state-of-the-art) or WebRTC VAD as fallback.
"""

import numpy as np
from typing import Optional

from application.config_loader import get_config
from application.logging_setup import get_logger

logger = get_logger(__name__)


class VoiceActivityDetector:
    """Voice Activity Detector using Silero VAD or WebRTC VAD."""

    def __init__(self, audio_config):
        self.audio_config = audio_config
        self._model = None
        self._vad_type = None
        self._initialized = False
        self._sample_rate = audio_config.sample_rate
        self._threshold = audio_config.vad_threshold

    async def initialize(self) -> bool:
        """Initialize VAD model."""
        # Try Silero VAD first (best quality)
        if await self._try_silero_vad():
            return True
        
        # Fallback to WebRTC VAD
        if await self._try_webrtc_vad():
            return True
        
        # Fallback to simple energy-based VAD
        logger.info("Using simple energy-based VAD")
        self._vad_type = 'energy'
        self._initialized = True
        return True

    async def _try_silero_vad(self) -> bool:
        """Try to initialize Silero VAD."""
        try:
            import torch
            # Load Silero VAD model
            model, utils = torch.hub.load(
                repo_or_dir='snakers4/silero-vad',
                model='silero_vad',
                force_reload=False,
                trust_repo=True
            )
            self._model = model
            self._vad_type = 'silero'
            self._initialized = True
            logger.info("Silero VAD initialized")
            return True
        except Exception as e:
            logger.debug(f"Silero VAD not available: {e}")
            return False

    async def _try_webrtc_vad(self) -> bool:
        """Try to initialize WebRTC VAD."""
        try:
            import webrtcvad
            # WebRTC VAD aggressiveness: 0-3 (3 most aggressive)
            self._model = webrtcvad.Vad(2)
            self._vad_type = 'webrtc'
            self._initialized = True
            logger.info("WebRTC VAD initialized")
            return True
        except ImportError:
            logger.debug("WebRTC VAD not available (install webrtcvad)")
            return False
        except Exception as e:
            logger.debug(f"WebRTC VAD error: {e}")
            return False

    def process(self, audio_chunk: np.ndarray) -> bool:
        """
        Process audio chunk and return True if speech detected.
        
        Args:
            audio_chunk: Float32 numpy array, mono, 16kHz
            
        Returns:
            True if speech detected, False otherwise
        """
        if not self._initialized:
            return False

        if self._vad_type == 'silero':
            return self._process_silero(audio_chunk)
        elif self._vad_type == 'webrtc':
            return self._process_webrtc(audio_chunk)
        else:
            return self._process_energy(audio_chunk)

    def _process_silero(self, audio_chunk: np.ndarray) -> bool:
        """Process with Silero VAD."""
        import torch
        
        try:
            # Silero expects 16kHz, 512 samples (32ms) or multiples
            # Pad or trim to 512 samples
            target_samples = 512
            if len(audio_chunk) < target_samples:
                audio_chunk = np.pad(audio_chunk, (0, target_samples - len(audio_chunk)))
            elif len(audio_chunk) > target_samples:
                audio_chunk = audio_chunk[:target_samples]
            
            # Convert to tensor
            tensor = torch.from_numpy(audio_chunk).float().unsqueeze(0)
            
            # Get speech probability
            with torch.no_grad():
                speech_prob = self._model(tensor, self._sample_rate).item()
            
            return speech_prob > self._threshold
        except Exception as e:
            logger.debug(f"Silero VAD process error: {e}")
            return False

    def _process_webrtc(self, audio_chunk: np.ndarray) -> bool:
        """Process with WebRTC VAD."""
        try:
            # WebRTC VAD requires 16-bit PCM at 8/16/32/48kHz
            # Frame size must be 10, 20, or 30ms
            frame_duration_ms = 30
            frame_size = int(self._sample_rate * frame_duration_ms / 1000)
            
            if len(audio_chunk) < frame_size:
                audio_chunk = np.pad(audio_chunk, (0, frame_size - len(audio_chunk)))
            elif len(audio_chunk) > frame_size:
                audio_chunk = audio_chunk[:frame_size]
            
            # Convert float32 [-1, 1] to int16
            pcm_data = (audio_chunk * 32767).astype(np.int16).tobytes()
            
            return self._model.is_speech(pcm_data, self._sample_rate)
        except Exception as e:
            logger.debug(f"WebRTC VAD process error: {e}")
            return False

    def _process_energy(self, audio_chunk: np.ndarray) -> bool:
        """Simple energy-based VAD fallback."""
        # Calculate RMS energy
        rms = np.sqrt(np.mean(audio_chunk ** 2))
        return rms > self._threshold

    def shutdown(self) -> None:
        """Clean up resources."""
        self._model = None
        self._initialized = False


class StreamingVAD:
    """Streaming VAD that maintains state across chunks."""

    def __init__(self, audio_config):
        self.vad = VoiceActivityDetector(audio_config)
        self._speech_frames = 0
        self._silence_frames = 0
        self._triggered = False
        self._min_speech_frames = 3  # Minimum frames to trigger speech
        self._max_silence_frames = 10  # Frames of silence before ending speech

    async def initialize(self) -> bool:
        return await self.vad.initialize()

    def process(self, audio_chunk: np.ndarray) -> bool:
        """Process chunk and return True if currently in speech segment."""
        is_speech = self.vad.process(audio_chunk)
        
        if is_speech:
            self._speech_frames += 1
            self._silence_frames = 0
            
            if self._speech_frames >= self._min_speech_frames:
                self._triggered = True
        else:
            self._silence_frames += 1
            if self._triggered:
                if self._silence_frames >= self._max_silence_frames:
                    self._triggered = False
                    self._speech_frames = 0
        
        return self._triggered

    def reset(self) -> None:
        """Reset VAD state."""
        self._speech_frames = 0
        self._silence_frames = 0
        self._triggered = False

    def shutdown(self) -> None:
        self.vad.shutdown()