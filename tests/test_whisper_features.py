"""whisper_features: the same spectrogram as faster-whisper, in less memory."""
import sys
import tracemalloc
import types

import numpy as np
import pytest

import transcribe_backends as tb
from whisper_features import BlockFeatureExtractor, use_blocks

BLOCK = 500     # 5 s: a minute of audio crosses a dozen block edges


class WholeExtractor:
    """faster-whisper 1.2.1's FeatureExtractor: everything in one go. The real
    one is used as well where the package is installed."""

    def __init__(self, feature_size=80):
        self.n_fft, self.hop_length, self.sampling_rate = 400, 160, 16000
        self.chunk_length = 30
        self.n_samples = 30 * 16000
        self.nb_max_frames = 3000
        self.time_per_frame = 0.01
        # Any non-negative matrix does: both sides multiply by the same one.
        self.mel_filters = np.random.default_rng(1).random(
            (feature_size, 201)).astype("float32")
        self.calls = 0

    def __call__(self, waveform, padding=160, chunk_length=None):
        self.calls += 1
        if chunk_length is not None:
            self.n_samples = chunk_length * self.sampling_rate
            self.nb_max_frames = self.n_samples // self.hop_length
        waveform = np.pad(waveform.astype(np.float32), (0, padding))
        waveform = np.pad(waveform, 200, mode="reflect")
        frames = np.lib.stride_tricks.sliding_window_view(waveform, 400)[::160]
        window = np.hanning(401)[:-1].astype("float32")
        stft = np.fft.rfft(frames * window, axis=-1).T.astype("complex64")
        mel = self.mel_filters @ (np.abs(stft[..., :-1]) ** 2)
        log_spec = np.log10(np.clip(mel, 1e-10, None))
        log_spec = np.maximum(log_spec, log_spec.max() - 8.0)
        return (log_spec + 4.0) / 4.0


def _real(feature_size):
    module = pytest.importorskip("faster_whisper.feature_extractor")
    return module.FeatureExtractor(feature_size=feature_size)


def _audio(samples):
    """Quiet noise with one loud stretch, so that the floor of the whole audio
    (its loudest frame minus 8) is not the floor of every block."""
    audio = np.random.default_rng(0).standard_normal(samples).astype(np.float32) * 1e-5
    audio[samples // 3:samples // 3 + 8000] *= 5e4
    return audio


@pytest.mark.parametrize("make", [WholeExtractor, _real], ids=["copy", "faster-whisper"])
@pytest.mark.parametrize("mels", [80, 128])
# A whole number of blocks, a frame and a sample either side of it, and a
# last block of a single frame.
@pytest.mark.parametrize("samples", [
    960000, 960000 - 1, 960000 + 1, 960000 - 160, 960000 + 160, 987654, BLOCK * 160 + 1])
def test_same_numbers_as_the_whole_audio_at_once(make, mels, samples):
    extractor = make(mels)
    audio = _audio(samples)
    before = audio.copy()
    whole = extractor(audio)
    blocks = BlockFeatureExtractor(extractor, BLOCK)(audio)
    assert blocks.dtype == whole.dtype == np.float32
    assert blocks.shape == whole.shape
    # The last bit of a float may depend on how BLAS splits a product.
    np.testing.assert_allclose(blocks, whole, rtol=0, atol=1e-6)
    assert np.array_equal(audio, before)


def test_short_audio_goes_to_the_original():
    extractor = WholeExtractor()
    lean = BlockFeatureExtractor(extractor, BLOCK)
    lean(_audio(BLOCK * 160))
    assert extractor.calls == 1
    lean(_audio(BLOCK * 160 + 1))
    assert extractor.calls == 1


def test_the_model_reads_its_settings_through_it():
    extractor = WholeExtractor()
    lean = BlockFeatureExtractor(extractor, BLOCK)
    assert (lean.sampling_rate, lean.nb_max_frames) == (16000, 3000)
    lean(_audio(960000), chunk_length=10)
    assert (lean.n_samples, lean.nb_max_frames) == (160000, 1000)


def test_memory_does_not_hold_the_whole_spectrum():
    extractor = WholeExtractor()
    audio = _audio(16000 * 120)

    def peak(extract):
        tracemalloc.start()
        try:
            extract(audio)
            return tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()

    assert peak(BlockFeatureExtractor(extractor, BLOCK)) < peak(extractor) / 4


def test_use_blocks_wraps_once_and_leaves_other_models_alone():
    model = types.SimpleNamespace(feature_extractor=WholeExtractor())
    use_blocks(model)
    wrapped = model.feature_extractor
    assert isinstance(wrapped, BlockFeatureExtractor)
    use_blocks(model)
    assert model.feature_extractor is wrapped
    assert not hasattr(use_blocks(types.SimpleNamespace()), "feature_extractor")


def test_the_pipeline_model_computes_in_blocks(monkeypatch):
    class FakeModel:
        def __init__(self, *args, **kwargs):
            self.feature_extractor = WholeExtractor()

    monkeypatch.setitem(sys.modules, "faster_whisper",
                        types.SimpleNamespace(WhisperModel=FakeModel))
    monkeypatch.setattr(tb, "_whisper_model", None)
    monkeypatch.setattr(tb, "_whisper_key", None)
    model, _device = tb._get_whisper_model()
    assert isinstance(model.feature_extractor, BlockFeatureExtractor)
