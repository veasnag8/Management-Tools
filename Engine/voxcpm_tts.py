"""
SNA-Dubber Engine: VoxCPM 2 Voice Cloning & Khmer Phonetic Bridge Module
Lazy-loads VoxCPM.from_pretrained("openbmb/VoxCPM-2") only when needed.
Transliterates Khmer text into accurate phonetic Latin spelling via Gemini (gemini-2.5-flash)
before zero-shot voice cloning, applies PITCH / VOICE SPEED / duration-fitting via FFmpeg/pydub,
and supports background preview playback via pygame.mixer or winsound.
"""

import os
import re
import sys
import json
import time
import threading
import subprocess
from typing import Any, Dict, List, Optional, Tuple

_VOXCPM_LOCK = threading.Lock()
_VOXCPM_MODEL = None
_PYGAME_INITIALIZED = False

KHMER_CHAR_RE = re.compile(r"[\u1780-\u17FF]")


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
) -> Optional[Dict[str, Any]]:
    """Resolves a voice identifier (profile id or character name) to a VoxCPM 2 profile."""
    if ref_audio_path and os.path.exists(ref_audio_path):
        return {
            "id": voice_id or "custom",
            "name": voice_id or "Custom",
            "ref_audio_path": ref_audio_path,
            "ref_transcript": ref_transcript or "",
        }

    key = (voice_id or "").strip()
    if key.lower().startswith("voxcpm:"):
        key = key[7:].strip()

    profiles = load_voice_profiles(profiles_path)
    for prof in profiles:
        pid = str(prof.get("id") or "").strip()
        pname = str(prof.get("name") or "").strip()
        if key and (pid.lower() == key.lower() or pname.lower() == key.lower()):
            return prof

    # If a specific profile wasn't matched, return the first valid profile if key is empty/generic
    if not key or key.lower() in ("default", "voxcpm"):
        for prof in profiles:
            if prof.get("ref_audio_path") and os.path.exists(prof["ref_audio_path"]):
                return prof
    return None


def _get_voxcpm_model():
    """Lazy-loads VoxCPM.from_pretrained('openbmb/VoxCPM-2') once per process."""
    global _VOXCPM_MODEL
    if _VOXCPM_MODEL is not None:
        return _VOXCPM_MODEL

    with _VOXCPM_LOCK:
        if _VOXCPM_MODEL is not None:
            return _VOXCPM_MODEL
        try:
            from voxcpm import VoxCPM  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "VoxCPM package is not installed. Install with: pip install voxcpm"
            ) from exc

        sys.stderr.write("Lazy-loading VoxCPM 2 model (openbmb/VoxCPM-2)...\n")
        _VOXCPM_MODEL = VoxCPM.from_pretrained("openbmb/VoxCPM-2")
        return _VOXCPM_MODEL


def transliterate_khmer_to_phonetic(
    text: str,
    api_keys: Any = "",
    model_name: str = "gemini-2.5-flash"
) -> str:
    """
    Converts Khmer text into accurate phonetic Latin spelling using Gemini (gemini-2.5-flash)
    so VoxCPM 2 can pronounce Khmer dialogue naturally.
    """
    clean_text = (text or "").strip()
    if not clean_text or not KHMER_CHAR_RE.search(clean_text):
        return clean_text

    try:
        from google import genai
        from translator import parse_api_keys, GeminiKeyPool

        keys = parse_api_keys(api_keys)
        if not keys:
            sys.stderr.write("No Gemini API key found for Khmer phonetic bridge; using original text.\n")
            return clean_text

        pool = GeminiKeyPool(keys)
        prompt = (
            "Transliterate the following Khmer dialogue into accurate, natural phonetic Latin/English "
            "syllables so a multilingual TTS model can pronounce it clearly in Khmer. "
            "Preserve punctuation, pauses, and tone. Output ONLY the phonetic Latin text with no explanation.\n\n"
            f"Khmer: {clean_text}"
        )

        for _ in range(len(keys)):
            key = pool.get_next_key()
            if not key:
                break
            try:
                client = genai.Client(api_key=key)
                resp = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                )
                phonetic = (getattr(resp, "text", None) or "").strip()
                if phonetic:
                    # Strip accidental quotes or markdown wrappers
                    phonetic = phonetic.strip("`\"' \n")
                    return phonetic
            except Exception as err:
                err_str = str(err).lower()
                if "429" in err_str or "quota" in err_str or "exhausted" in err_str:
                    pool.mark_exhausted(key)
                    continue
                sys.stderr.write(f"Gemini phonetic bridge error: {err}\n")
                break
    except Exception as exc:
        sys.stderr.write(f"Khmer phonetic bridge unavailable: {exc}\n")

    return clean_text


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

    # Clamp parameters to safe studio ranges
    speed = max(0.5, min(2.0, float(speed or 1.0)))
    volume = max(0.1, min(3.0, float(volume or 1.0)))
    pitch_hz = max(-50, min(50, int(pitch_hz or 0)))

    # Convert pitch_hz (-50..+50) into a subtle pitch factor (approx +/- 25%)
    pitch_factor = 1.0 + (pitch_hz / 200.0)
    pitch_factor = max(0.75, min(1.35, pitch_factor))

    # Build FFmpeg filter chain:
    # 1. Pitch shift via asetrate + aresample, then compensate tempo with atempo
    filters: List[str] = []
    effective_tempo = speed

    if abs(pitch_factor - 1.0) > 0.005:
        base_rate = 24000
        shifted_rate = int(round(base_rate * pitch_factor))
        filters.append(f"aresample={base_rate}")
        filters.append(f"asetrate={shifted_rate}")
        filters.append(f"aresample={base_rate}")
        effective_tempo = speed / pitch_factor

    # Chain atempo filters (FFmpeg atempo supports 0.5..2.0 per stage)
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

    # Pydub fallback if FFmpeg failed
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
        # 1. Try pygame.mixer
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

        # 2. Fallback to Windows built-in winsound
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
    Synthesizes a single line using VoxCPM 2 zero-shot voice cloning + Khmer phonetic bridge.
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
    if not profile or not profile.get("ref_audio_path") or not os.path.exists(profile["ref_audio_path"]):
        return {
            "success": False,
            "error": f"VoxCPM 2 voice profile '{voice_id}' has no valid reference audio (.wav/.mp3)."
        }

    # Transliterate Khmer text to phonetic Latin spelling via Gemini 2.5 Flash
    phonetic_text = transliterate_khmer_to_phonetic(clean_text, api_keys=api_keys)

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    raw_wav = output_path + ".voxcpm_raw.wav"

    try:
        model = _get_voxcpm_model()
        import soundfile as sf  # type: ignore

        wav_tensor = model.generate(
            text=phonetic_text,
            prompt_wav_path=profile["ref_audio_path"],
            prompt_text=profile.get("ref_transcript") or None,
            cfg_value=2.0,
            inference_timesteps=10,
            normalize=True,
            denoise=False,
        )

        sample_rate = getattr(getattr(model, "tts_model", None), "sample_rate", 44100) or 44100
        sf.write(raw_wav, wav_tensor, sample_rate)

        if not _apply_audio_adjustments(raw_wav, output_path, speed=speed, volume=volume, pitch_hz=pitch_hz):
            return {"success": False, "error": "Failed to apply pitch/speed adjustments to VoxCPM 2 output"}

        if max_duration_ms > 0:
            from dubbing_tts import auto_fit_duration

            auto_fit_duration(output_path, max_duration_ms)

        from dubbing_tts import get_audio_duration_ms

        duration_ms = get_audio_duration_ms(output_path)
        return {
            "success": True,
            "engine": "voxcpm",
            "output_path": output_path,
            "voice": profile.get("name") or voice_id,
            "phonetic_text": phonetic_text,
            "duration_ms": duration_ms,
        }
    except Exception as exc:
        return {
            "success": False,
            "engine": "voxcpm",
            "error": str(exc),
        }
    finally:
        if os.path.exists(raw_wav):
            try:
                os.remove(raw_wav)
            except OSError:
                pass
