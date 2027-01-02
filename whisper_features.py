"""Whisper's log-mel spectrogram, computed a few minutes at a time.

faster-whisper computes it for the whole audio in one go, and its windowed
frames and complex spectrum hold several GB per hour of speech until it is
done: a source of a few hours took all the memory of a 16 GB host and the
kernel killed the job. Only the finished spectrogram (80 or 128 numbers per
10 ms) has to exist whole, so the steps before it run block by block. The
arithmetic is faster-whisper's own, step for step, so the numbers, and with
them the words, are the same (tests/test_whisper_features.py compares both).
"""
import numpy as np

# 5 minutes of 10 ms frames.
BLOCK_FRAMES = 30000


class BlockFeatureExtractor:
    """Stands in for a model's ``feature_extractor``. Audio of up to one block
    goes to the original, and every other attribute is the original's."""

    def __init__(self, original, block_frames=BLOCK_FRAMES):
        self._original = original
        self._block_frames = block_frames

    def __getattr__(self, name):
        # A copy or unpickle asks before __init__ ran.
        if name.startswith("_"):
            raise AttributeError(name)
        return getattr(self._original, name)

    def __call__(self, waveform, padding=160, chunk_length=None):
        fx = self._original
        if len(waveform) <= self._block_frames * fx.hop_length:
            return fx(waveform, padding=padding, chunk_length=chunk_length)
        if chunk_length is not None:
            # The model reads these two back from its extractor.
            fx.n_samples = chunk_length * fx.sampling_rate
            fx.nb_max_frames = fx.n_samples // fx.hop_length
        return self._log_mel(waveform, padding)

    def _log_mel(self, waveform, padding):
        fx = self._original
        n_fft, hop = fx.n_fft, fx.hop_length
        waveform = waveform.astype(np.float32, copy=False)
        if padding:
            waveform = np.pad(waveform, (0, padding))
        waveform = np.pad(waveform, n_fft // 2, mode="reflect")
        window = np.hanning(n_fft + 1)[:-1].astype("float32")

        # One short of the frames that fit: faster-whisper drops the last one.
        total = (len(waveform) - n_fft) // hop
        log_spec = np.empty((fx.mel_filters.shape[0], total), dtype=np.float32)
        for start in range(0, total, self._block_frames):
            end = min(total, start + self._block_frames)
            samples = waveform[start * hop:(end - 1) * hop + n_fft]
            frames = np.lib.stride_tricks.sliding_window_view(samples, n_fft)[::hop]
            spectrum = np.fft.rfft(frames * window, axis=-1).astype("complex64")
            mel = fx.mel_filters @ (np.abs(spectrum.T) ** 2)
            log_spec[:, start:end] = np.log10(np.clip(mel, 1e-10, None))

        # Against the loudest frame of the whole audio, never of one block.
        np.maximum(log_spec, log_spec.max() - 8.0, out=log_spec)
        log_spec += 4.0
        log_spec /= 4.0
        return log_spec


def use_blocks(model):
    """Make a faster-whisper ``model`` compute its features in blocks."""
    original = getattr(model, "feature_extractor", None)
    if original is not None and not isinstance(original, BlockFeatureExtractor):
        model.feature_extractor = BlockFeatureExtractor(original)
    return model
