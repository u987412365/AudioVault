from contextlib import closing
from pathlib import Path

import numpy as np
import soundfile as sf


class NoAudio(ValueError):
    pass


class MP4Reader:
    """Decode the first audio stream in bounded chunks, in sample coordinates."""

    def __init__(self, path):
        import av

        self.container = av.open(
            str(path), format="mov", options={"protocol_whitelist": "file"}
        )
        try:
            if not self.container.streams.audio:
                raise NoAudio("오디오 트랙 없음")
            self.stream = self.container.streams.audio[0]
            codec = self.stream.codec_context
            if codec is None:
                raise ValueError("지원하지 않는 오디오 코덱")
            self.samplerate = codec.sample_rate
            self.channels = codec.channels
            self.subtype = codec.name.upper()
            self.origin = self.stream.start_time or 0
            self.scale = self.stream.time_base * self.samplerate
            if not self.channels or not self.samplerate:
                raise ValueError("잘못된 오디오 정보")
            if self.stream.duration is not None:
                self.length = round(self.stream.duration * self.scale)
            elif self.container.duration:
                self.length = round(
                    self.container.duration * self.samplerate / av.time_base
                )
            else:
                raise ValueError("재생 시간 정보 없음")
            self.position = 0
            self.frames = self.decode()
            self.pending = None
        except Exception:
            self.close()
            raise

    def __len__(self):
        return self.length

    def close(self):
        self.frames = None
        self.pending = None
        self.container.close()

    def tell(self):
        return self.position

    def seek(self, pos):
        if pos != self.position:
            # Decode a short preroll for AAC overlap and discard samples up to pos.
            start = max(0, pos - self.samplerate // 4)
            self.container.seek(
                self.origin + int(start / self.scale), stream=self.stream
            )
            self.frames = self.decode()
            self.pending = None
            self.position = pos
        return pos

    def decode(self):
        import av

        converter = av.AudioResampler(format="fltp")
        for frame in self.container.decode(self.stream):
            for audio in converter.resample(frame):
                skip = 0
                if audio.pts is not None:
                    first = round(
                        audio.pts * audio.time_base * self.samplerate
                        - self.origin * self.scale
                    )
                    skip = max(0, self.position - first)
                if skip < audio.samples:
                    yield audio.to_ndarray().T[skip:]

    def read(self, frames, *, dtype, always_2d):
        size = min(frames, self.length - self.position)
        out = np.empty((size, self.channels), dtype=dtype)
        count = 0
        while count < size:
            if self.pending is None or not len(self.pending):
                self.pending = next(self.frames, None)
                if self.pending is None:
                    break
            n = min(size - count, len(self.pending))
            out[count : count + n] = self.pending[:n]
            self.pending = self.pending[n:]
            self.position += n
            count += n
        return out[:count]

    def blocks(self, blocksize, **kwargs):
        while len(block := self.read(blocksize, **kwargs)):
            yield block


def open_audio(path):
    if Path(path).suffix.lower() == ".mp4":
        return MP4Reader(path)
    return sf.SoundFile(path, "r")


def waveform(path, stop):
    with closing(open_audio(path)) as f:
        bins = 32768  # up to 2048 samples across the view at 16x zoom
        step = max(1, (len(f) + bins - 1) // bins)
        # Bound decoding memory even for hour-long, multi-channel recordings.
        block_size = max(1, 262144 // f.channels)
        peaks = np.zeros(bins, dtype=np.float32)
        offset = 0
        for block in f.blocks(blocksize=block_size, dtype="float32", always_2d=True):
            if stop():
                return []
            values = np.abs(block).max(axis=1)
            indices = (offset + np.arange(len(values))) // step
            np.maximum.at(peaks, indices.clip(max=bins - 1), values)
            offset += len(values)
        return np.nan_to_num(peaks[: (offset + step - 1) // step]).clip(0, 1).tolist()


def output_devices():
    try:
        import sounddevice as sd
    except (ImportError, OSError):
        return {}

    try:
        hosts = sd.query_hostapis()
        return {
            f"{device['name']} · {hosts[device['hostapi']]['name']}": i
            for i, device in enumerate(sd.query_devices())
            if device["max_output_channels"] >= 2
        }
    except sd.PortAudioError:
        return {}


class Player:
    def __init__(self):
        self.stream = self.file = None
        self.device = None
        self.volume = 0.8
        self.loop = False
        self.position = 0
        self.error = ""
        self.path = None

    def close(self):
        if self.stream:
            self.stream.close()
            self.stream = None
        if self.file:
            self.file.close()
            self.file = None
        self.path = None
        self.position = 0
        self.error = ""

    @property
    def active(self):
        return bool(self.stream and self.stream.active)

    def play(self, path, ms):
        import sounddevice as sd

        self.close()
        try:
            self.file = open_audio(path)
            if not len(self.file):
                raise ValueError("빈 오디오 파일")
            self.path = path
            self.position = ms
            self.file.seek(
                min(len(self.file) - 1, round(ms * self.file.samplerate / 1000))
            )
            self.stream = sd.OutputStream(
                device=self.device,
                samplerate=self.file.samplerate,
                channels=2,
                dtype="float32",
                callback=self.callback,
            )
            self.stream.start()
        except Exception:
            self.close()
            raise

    def callback(self, out, frames, timing, status):
        import sounddevice as sd

        try:
            done = self.fill(out)
        except (RuntimeError, OSError, ValueError) as exc:
            self.error = str(exc)
            out.fill(0)
            raise sd.CallbackAbort
        if done:
            raise sd.CallbackStop

    def fill(self, out):
        offset = 0
        last = len(self.file)
        while offset < len(out):
            pos = self.file.tell()
            if self.loop and pos >= last:
                pos = self.file.seek(0)
            block = self.file.read(
                min(len(out) - offset, last - pos), dtype="float32", always_2d=True
            )
            if not len(block):
                self.position = round(len(self.file) * 1000 / self.file.samplerate)
                out[offset:] = 0
                return True
            out[offset : offset + len(block)] = block[:, :2] * self.volume
            offset += len(block)
            self.position = round(self.file.tell() * 1000 / self.file.samplerate)
        return False
