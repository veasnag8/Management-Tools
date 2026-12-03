"""
SNA-Dubber Engine: Facebook MMS-TTS Khmer (facebook/mms-tts-khm) Module
Lazy-loads VitsModel.from_pretrained("facebook/mms-tts-khm") and AutoTokenizer
only when needed. Synthesizes native Khmer text directly without external transliteration,
applies PITCH / VOICE SPEED / duration-fitting via FFmpeg/pydub, and supports background
preview playback via pygame.mixer or winsound.
"""

import os
import sys
import json
import time
import threading
import subprocess
from typing import Any, Dict, List, Optional

_MMS_LOCK = threading.Lock()
_MMS_MODEL = None
_MMS_TOKENIZER = None
_PYGAME_INITIALIZED = False


def get_default_profiles_path() -> str:
    """Returns the canonical path to voice_profiles.json."""
    local_appdata = os.environ.get("LOCALAPPDATA", "")
    if local_appdata:
        app_dir = os.path.join(local_appdata, "SNA-Dubber")
        os.makedirs(app_dir, exist_ok=True)
        return os.path.join(app_dir, "voice_profiles.json")
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "voice_profiles.json"))


def load_voice_profiles(profiles_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """Loads Character Voice Profiles from voice_profiles.json."""
    candidates = [
        profiles_path,
        get_default_profiles_path(),
        os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "voice_profiles.json")),
    ]
    for path in candidates:
        if path and os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8-sig") as f:
                    data = json.load(f)
                if isinstance(data, list):
                    return data
                if isinstance(data, dict) and isinstance(data.get("profiles"), list):
                    return data["profiles"]
            except Exception as exc:
                sys.stderr.write(f"Failed to read voice_profiles.json ({path}): {exc}\n")
    return []


def resolve_voice_profile(
    voice_id: str,
    ref_audio_path: str = "",
    ref_transcript: str = "",
    profiles_path: Optional[str] = None
) -> Dict[str, Any]:
    """Resolves a voice identifier (profile id or character name) to a Character Voice Profile."""
    key = (voice_id or "").strip()
    if key.lower().startswith("voxcpm:"):
        key = key[7:].strip()

    profiles = load_voice_profiles(profiles_path)
    for prof in profiles:
        pid = str(prof.get("id") or "").strip()
        pname = str(prof.get("name") or "").strip()
        if key and (pid.lower() == key.lower() or pname.lower() == key.lower()):
            return prof

    return {
        "id": key or "default",
        "name": key or "Khmer MMS Default",
        "ref_audio_path": ref_audio_path or "",
        "ref_transcript": ref_transcript or "",
    }


def _infer_character_pitch_offset(profile_name: str, pitch_hz: int) -> int:
    """Applies a subtle character pitch offset when the user hasn't set a manual pitch."""
    if pitch_hz != 0:
        return pitch_hz
    low = (profile_name or "").strip().lower()
    if any(k in low for k in ("heroine", "female", "srey", "woman", "girl")):
        return 14
    if any(k in low for k in ("villain", "boss", "dark", "demon")):
        return -10
    if any(k in low for k in ("hero", "male", "boy", "man")):
        return -3
    return 0


def _get_mms_khm_model():
    """Lazy-loads facebook/mms-tts-khm (VitsModel + AutoTokenizer) once per process."""
    global _MMS_MODEL, _MMS_TOKENIZER
    if _MMS_MODEL is not None and _MMS_TOKENIZER is not None:
        return _MMS_MODEL, _MMS_TOKENIZER

    with _MMS_LOCK:
        if _MMS_MODEL is not None and _MMS_TOKENIZER is not None:
            return _MMS_MODEL, _MMS_TOKENIZER
        try:
            from transformers import VitsModel, AutoTokenizer  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "transformers is not installed. Install with: pip install transformers torch scipy"
            ) from exc

        sys.stderr.write("Lazy-loading facebook/mms-tts-khm model...\n")
        _MMS_TOKENIZER = AutoTokenizer.from_pretrained("facebook/mms-tts-khm")
        _MMS_MODEL = VitsModel.from_pretrained("facebook/mms-tts-khm")
        _MMS_MODEL.eval()
        return _MMS_MODEL, _MMS_TOKENIZER


def _apply_audio_adjustments(
    input_wav: str,
    output_path: str,
    speed: float = 1.0,
    volume: float = 1.0,
    pitch_hz: int = 0
) -> bool:
    """
    Applies PITCH, VOICE SPEED, and volume adjustments using FFmpeg (with pydub fallback)
    and outputs either .wav or .mp3 depending on output_path extension.
    """
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    ext = os.path.splitext(output_path)[1].lower()

    speed = max(0.5, min(2.0, float(speed or 1.0)))
    volume = max(0.1, min(3.0, float(volume or 1.0)))
    pitch_hz = max(-50, min(50, int(pitch_hz or 0)))

    pitch_factor = 1.0 + (pitch_hz / 200.0)
    pitch_factor = max(0.75, min(1.35, pitch_factor))

    filters: List[str] = []
    effective_tempo = speed

    if abs(pitch_factor - 1.0) > 0.005:
        base_rate = 24000
        shifted_rate = int(round(base_rate * pitch_factor))
        filters.append(f"aresample={base_rate}")
        filters.append(f"asetrate={shifted_rate}")
        filters.append(f"aresample={base_rate}")
        effective_tempo = speed / pitch_factor

    t = effective_tempo
    while t > 2.0:
        filters.append("atempo=2.0")
        t /= 2.0
    while t < 0.5:
        filters.append("atempo=0.5")
        t /= 0.5
    if abs(t - 1.0) > 0.005:
        filters.append(f"atempo={t:.4f}")

    if abs(volume - 1.0) > 0.02:
        filters.append(f"volume={volume:.2f}")
    filters.append("alimiter=limit=0.98")

    codec_args = ["-c:a", "pcm_s16le"] if ext == ".wav" else ["-c:a", "libmp3lame", "-b:a", "192k"]
    cmd = ["ffmpeg", "-y", "-i", input_wav]
    if filters:
        cmd.extend(["-filter:a", ",".join(filters)])
    cmd.extend(codec_args)
    cmd.append(output_path)

    try:
        res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
        if res.returncode == 0 and os.path.exists(output_path) and os.path.getsize(output_path) > 100:
            return True
    except Exception as exc:
        sys.stderr.write(f"FFmpeg audio adjustment error: {exc}\n")

    try:
        from pydub import AudioSegment  # type: ignore

        seg = AudioSegment.from_file(input_wav)
        if abs(pitch_factor - 1.0) > 0.005:
            new_sr = int(seg.frame_rate * pitch_factor)
            seg = seg._spawn(seg.raw_data, overrides={"frame_rate": new_sr}).set_frame_rate(24000)
        if abs(speed - 1.0) > 0.02:
            seg = seg.speedup(playback_speed=max(1.01, speed)) if speed > 1.0 else seg
        fmt = "wav" if ext == ".wav" else "mp3"
        seg.export(output_path, format=fmt)
        return os.path.exists(output_path) and os.path.getsize(output_path) > 100
    except Exception:
        pass

    return False


def play_preview_async(wav_path: str, block: bool = False) -> bool:
    """
    Plays a preview .wav file using pygame.mixer or winsound in a background threading.Thread
    so the GUI never freezes.
    """
    if not wav_path or not os.path.exists(wav_path):
        return False

    def _worker():
        global _PYGAME_INITIALIZED
        try:
            import pygame  # type: ignore

            if not _PYGAME_INITIALIZED:
                pygame.mixer.init()
                _PYGAME_INITIALIZED = True
            pygame.mixer.music.load(wav_path)
            pygame.mixer.music.play()
            while pygame.mixer.music.get_busy():
                time.sleep(0.05)
            return
        except Exception:
            pass

        try:
            import winsound

            flags = winsound.SND_FILENAME | (0 if block else winsound.SND_ASYNC)
            winsound.PlaySound(wav_path, flags)
        except Exception as exc:
            sys.stderr.write(f"Audio preview playback error: {exc}\n")

    if block:
        _worker()
    else:
        t = threading.Thread(target=_worker, daemon=True)
        t.start()
    return True


def synthesize_voxcpm_sentence(
    text: str,
    output_path: str,
    voice_id: str = "",
    ref_audio_path: str = "",
    ref_transcript: str = "",
    speed: float = 1.0,
    volume: float = 1.0,
    pitch_hz: int = 0,
    max_duration_ms: int = 0,
    api_keys: Any = "",
    profiles_path: Optional[str] = None
) -> Dict[str, Any]:
    """
    Synthesizes a single Khmer sentence using facebook/mms-tts-khm.
    """
    clean_text = (text or "").strip()
    if not clean_text:
        return {"success": False, "error": "Empty text"}

    profile = resolve_voice_profile(
        voice_id=voice_id,
        ref_audio_path=ref_audio_path,
        ref_transcript=ref_transcript,
        profiles_path=profiles_path,
    )
    effective_pitch = _infer_character_pitch_offset(profile.get("name") or voice_id, pitch_hz)

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    raw_wav = output_path + ".mms_raw.wav"

    try:
        import torch  # type: ignore
        import soundfile as sf  # type: ignore

        model, tokenizer = _get_mms_khm_model()
        inputs = tokenizer(clean_text, return_tensors="pt")

        with torch.no_grad():
            waveform = model(**inputs).waveform

        audio_np = waveform.squeeze().cpu().numpy()
        sample_rate = getattr(getattr(model, "config", None), "sampling_rate", 16000) or 16000
        sf.write(raw_wav, audio_np, sample_rate)

        if not _apply_audio_adjustments(
            raw_wav, output_path, speed=speed, volume=volume, pitch_hz=effective_pitch
        ):
            return {"success": False, "error": "Failed to apply pitch/speed adjustments to facebook/mms-tts-khm output"}

        if max_duration_ms > 0:
            from dubbing_tts import auto_fit_duration

            auto_fit_duration(output_path, max_duration_ms)

        from dubbing_tts import get_audio_duration_ms

        duration_ms = get_audio_duration_ms(output_path)
        return {
            "success": True,
            "engine": "mms-tts-khm",
            "model": "facebook/mms-tts-khm",
            "output_path": output_path,
            "voice": profile.get("name") or voice_id,
            "duration_ms": duration_ms,
        }
    except Exception as exc:
        return {
            "success": False,
            "engine": "mms-tts-khm",
            "model": "facebook/mms-tts-khm",
            "error": str(exc),
        }
    finally:
        if os.path.exists(raw_wav):
            try:
                os.remove(raw_wav)
            except OSError:
                pass
