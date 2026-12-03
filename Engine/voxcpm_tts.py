"""
SNA-Dubber Engine: Unified Voice Library (facebook/mms-tts-khm + VoxCPM 2)
- Built-in 10 MMS Khmer Presets (engine: "mms") using librosa pitch shift & FFmpeg/librosa tempo
- Custom VoxCPM 2 Cloned Voices (engine: "voxcpm2") using Gemini 2.5 Flash Khmer phonetic bridge
- Khmer number-to-words normalizer inside clean_subtitle_text()
- Non-blocking background preview playback via pygame.mixer or winsound
"""

import os
import re
import sys
import json
import time
import threading
import subprocess
from typing import Any, Dict, List, Optional

_MMS_LOCK = threading.Lock()
_MMS_MODEL = None
_MMS_TOKENIZER = None

_VOXCPM_LOCK = threading.Lock()
_VOXCPM_MODEL = None

_PYGAME_INITIALIZED = False

KHMER_CHAR_RE = re.compile(r"[\u1780-\u17FF]")

_KHMER_DIGITS_MAP = str.maketrans("០១២៣៤៥៦៧៨៩", "0123456789")
_KHMER_ONES = ["សូន្យ", "មួយ", "ពីរ", "បី", "បួន", "ប្រាំ", "ប្រាំមួយ", "ប្រាំពីរ", "ប្រាំបី", "ប្រាំបួន"]
_KHMER_TENS = ["", "ដប់", "ម្ភៃ", "សាមសិប", "សែសិប", "ហាសិប", "ហុកសិប", "ចិតសិប", "ប៉ែតសិប", "កៅសិប"]

BUILTIN_MMS_PRESETS: List[Dict[str, Any]] = [
    {"id": "mms_piseth", "index": 1, "name": "Piseth (ពិសិដ្ឋ)", "gender_age": "ប្រុស • វ័យកណ្តាល", "role": "អ្នកនិទានរឿង", "engine": "mms", "model": "facebook/mms-tts-khm", "pitch": -1.5, "speed": 1.05, "builtin": True},
    {"id": "mms_dara", "index": 2, "name": "Dara (ដារ៉ា)", "gender_age": "ប្រុស • យុវវ័យ", "role": "តួឯកប្រុស", "engine": "mms", "model": "facebook/mms-tts-khm", "pitch": -0.5, "speed": 1.10, "builtin": True},
    {"id": "mms_sreymom", "index": 3, "name": "Srey Mom (ស្រីមុំ)", "gender_age": "ស្រី • យុវវ័យ", "role": "តួឯកស្រី", "engine": "mms", "model": "facebook/mms-tts-khm", "pitch": 1.8, "speed": 1.08, "builtin": True},
    {"id": "mms_kosal", "index": 4, "name": "Kosal (កុសល)", "gender_age": "ប្រុស • ចាស់ទុំ", "role": "ព្រឹទ្ធាចារ្យ/គ្រូ", "engine": "mms", "model": "facebook/mms-tts-khm", "pitch": -3.5, "speed": 0.95, "builtin": True},
    {"id": "mms_vireak", "index": 5, "name": "Vireak (វីរៈ)", "gender_age": "ប្រុស • យុវវ័យ", "role": "តួចិត្តអាក្រក់", "engine": "mms", "model": "facebook/mms-tts-khm", "pitch": 0.5, "speed": 1.15, "builtin": True},
    {"id": "mms_nita", "index": 6, "name": "Nita (នីតា)", "gender_age": "ស្រី • ក្មេងស្រី", "role": "តួរងស្រី/ប្អូនស្រី", "engine": "mms", "model": "facebook/mms-tts-khm", "pitch": 2.8, "speed": 1.15, "builtin": True},
    {"id": "mms_rith", "index": 7, "name": "Rith (រិទ្ធ)", "gender_age": "ប្រុស • យុវវ័យ", "role": "មិត្តភក្តិ/តួកំប្លែង", "engine": "mms", "model": "facebook/mms-tts-khm", "pitch": 0.0, "speed": 1.12, "builtin": True},
    {"id": "mms_tevy", "index": 8, "name": "Tevy (ទេវី)", "gender_age": "ស្រី • វ័យកណ្តាល", "role": "ម្ចាស់ក្សត្រី/មេដឹកនាំ", "engine": "mms", "model": "facebook/mms-tts-khm", "pitch": 1.0, "speed": 1.00, "builtin": True},
    {"id": "mms_veasna", "index": 9, "name": "Veasna (វាសនា)", "gender_age": "ប្រុស • កុមារា", "role": "តួឯកកាលនៅក្មេង", "engine": "mms", "model": "facebook/mms-tts-khm", "pitch": 3.2, "speed": 1.12, "builtin": True},
    {"id": "mms_yeaymao", "index": 10, "name": "Yeay Mao (យាយម៉ៅ)", "gender_age": "ស្រី • ចាស់ជរា", "role": "យាយ/គ្រូធ្មប់", "engine": "mms", "model": "facebook/mms-tts-khm", "pitch": -2.2, "speed": 0.92, "builtin": True},
]


def _int_to_khmer_words(n: int) -> str:
    """Converts a non-negative integer into Khmer words (supports up to billions)."""
    if n < 0:
        return "ដក " + _int_to_khmer_words(-n)
    if n < 10:
        return _KHMER_ONES[n]
    if n < 100:
        t, o = divmod(n, 10)
        return _KHMER_TENS[t] + (_KHMER_ONES[o] if o > 0 else "")
    if n < 1000:
        h, rem = divmod(n, 100)
        return _KHMER_ONES[h] + "រយ" + (_int_to_khmer_words(rem) if rem > 0 else "")
    if n < 10000:
        th, rem = divmod(n, 1000)
        return _KHMER_ONES[th] + "ពាន់" + (_int_to_khmer_words(rem) if rem > 0 else "")
    if n < 100000:
        muen, rem = divmod(n, 10000)
        return _KHMER_ONES[muen] + "ម៉ឺន" + (_int_to_khmer_words(rem) if rem > 0 else "")
    if n < 1000000:
        saen, rem = divmod(n, 100000)
        return _KHMER_ONES[saen] + "សែន" + (_int_to_khmer_words(rem) if rem > 0 else "")
    if n < 1000000000:
        mil, rem = divmod(n, 1000000)
        return _int_to_khmer_words(mil) + "លាន" + (_int_to_khmer_words(rem) if rem > 0 else "")
    bil, rem = divmod(n, 1000000000)
    return _int_to_khmer_words(bil) + "ពាន់លាន" + (_int_to_khmer_words(rem) if rem > 0 else "")


def clean_subtitle_text(text: str) -> str:
    """
    Cleans subtitle markup and converts numeric digits (Arabic & Khmer)
    into Khmer words before tokenizing for facebook/mms-tts-khm.
    """
    if not text:
        return ""
    cleaned = re.sub(r"\{\\[^}]+\}", " ", text)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    # Normalize Khmer digits (០-៩) to ASCII digits first
    cleaned = cleaned.translate(_KHMER_DIGITS_MAP)

    def _replace_number(match: re.Match) -> str:
        raw = match.group(0).replace(",", "")
        if "." in raw:
            parts = raw.split(".", 1)
            try:
                left = _int_to_khmer_words(int(parts[0])) if parts[0] else "សូន្យ"
                right = " ".join(_KHMER_ONES[int(ch)] for ch in parts[1] if ch.isdigit())
                return f"{left} ចុច {right}" if right else left
            except Exception:
                return raw
        try:
            val = int(raw)
            if len(raw) > 10:
                return " ".join(_KHMER_ONES[int(ch)] for ch in raw)
            return _int_to_khmer_words(val)
        except Exception:
            return raw

    cleaned = re.sub(r"\d[\d,]*(?:\.\d+)?", _replace_number, cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def get_voice_library_path() -> str:
    """Returns the canonical path to voice_library.json."""
    local_appdata = os.environ.get("LOCALAPPDATA", "")
    if local_appdata:
        app_dir = os.path.join(local_appdata, "SNA-Dubber")
        os.makedirs(app_dir, exist_ok=True)
        return os.path.join(app_dir, "voice_library.json")
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "voice_library.json"))


def load_voice_library(profiles_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """Loads the unified Voice Library (MMS presets + VoxCPM 2 cloned voices)."""
    candidates = [
        profiles_path,
        get_voice_library_path(),
        os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "voice_library.json")),
    ]
    for path in candidates:
        if path and os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8-sig") as f:
                    data = json.load(f)
                if isinstance(data, list) and len(data) > 0:
                    return data
            except Exception as exc:
                sys.stderr.write(f"Failed to read voice_library.json ({path}): {exc}\n")
    return list(BUILTIN_MMS_PRESETS)


def resolve_voice_entry(
    voice_id: str,
    ref_audio_path: str = "",
    ref_transcript: str = "",
    profiles_path: Optional[str] = None
) -> Dict[str, Any]:
    """Resolves a voice identifier (id, name, or voxcpm:/mms: prefix) to a Voice Library entry."""
    if ref_audio_path and os.path.exists(ref_audio_path):
        return {
            "id": voice_id or "custom_voxcpm2",
            "name": voice_id or "Custom Clone",
            "engine": "voxcpm2",
            "pitch": 0.0,
            "speed": 1.0,
            "ref_audio_path": ref_audio_path,
            "ref_transcript": ref_transcript or "",
        }

    key = (voice_id or "").strip()
    for prefix in ("mms:", "voxcpm2:", "voxcpm:"):
        if key.lower().startswith(prefix):
            key = key[len(prefix):].strip()
            break

    library = load_voice_library(profiles_path)
    for entry in library:
        eid = str(entry.get("id") or "").strip()
        ename = str(entry.get("name") or "").strip()
        if key and (eid.lower() == key.lower() or ename.lower() == key.lower()):
            return entry

    # Partial match on English name (e.g. "piseth" -> "Piseth (ពិសិដ្ឋ)")
    key_low = key.lower()
    if key_low:
        for entry in library:
            ename = str(entry.get("name") or "").lower()
            if key_low in ename:
                return entry

    return library[0] if library else dict(BUILTIN_MMS_PRESETS[0])


def _ensure_packages(packages: List[str]) -> None:
    """Installs missing Python packages in the active interpreter on first use."""
    try:
        sys.stderr.write(f"Installing missing Python packages: {', '.join(packages)}...\n")
        env = dict(os.environ)
        if os.path.exists("D:\\"):
            tmp_dir = "D:\\_pip_tmp"
            os.makedirs(tmp_dir, exist_ok=True)
            env["TEMP"] = tmp_dir
            env["TMP"] = tmp_dir
            env["PIP_NO_CACHE_DIR"] = "1"
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "--no-cache-dir", "--quiet", *packages],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            env=env,
            check=True,
        )
    except Exception as exc:
        raise RuntimeError(
            f"Missing required packages ({', '.join(packages)}) and auto-install failed: {exc}"
        ) from exc


def _get_mms_khm_model():
    """Lazy-loads facebook/mms-tts-khm (VitsModel + AutoTokenizer) once per process."""
    global _MMS_MODEL, _MMS_TOKENIZER
    if _MMS_MODEL is not None and _MMS_TOKENIZER is not None:
        return _MMS_MODEL, _MMS_TOKENIZER

    with _MMS_LOCK:
        if _MMS_MODEL is not None and _MMS_TOKENIZER is not None:
            return _MMS_MODEL, _MMS_TOKENIZER
        try:
            import torch  # type: ignore
            import soundfile  # type: ignore
            from transformers import VitsModel, AutoTokenizer  # type: ignore
        except ImportError:
            _ensure_packages(["transformers", "torch", "scipy", "soundfile", "librosa"])
            from transformers import VitsModel, AutoTokenizer  # type: ignore

        sys.stderr.write("Lazy-loading facebook/mms-tts-khm model...\n")
        _MMS_TOKENIZER = AutoTokenizer.from_pretrained("facebook/mms-tts-khm")
        _MMS_MODEL = VitsModel.from_pretrained("facebook/mms-tts-khm")
        _MMS_MODEL.eval()
        return _MMS_MODEL, _MMS_TOKENIZER


def _get_voxcpm_model():
    """Lazy-loads VoxCPM.from_pretrained('openbmb/VoxCPM-2') once per process."""
    global _VOXCPM_MODEL
    if _VOXCPM_MODEL is not None:
        return _VOXCPM_MODEL

    with _VOXCPM_LOCK:
        if _VOXCPM_MODEL is not None:
            return _VOXCPM_MODEL
        try:
            import soundfile  # type: ignore
            from voxcpm import VoxCPM  # type: ignore
        except ImportError:
            _ensure_packages(["voxcpm", "soundfile"])
            from voxcpm import VoxCPM  # type: ignore

        sys.stderr.write("Lazy-loading VoxCPM 2 model (openbmb/VoxCPM-2)...\n")
        _VOXCPM_MODEL = VoxCPM.from_pretrained("openbmb/VoxCPM-2")
        return _VOXCPM_MODEL


def transliterate_khmer_to_phonetic(
    text: str,
    api_keys: Any = "",
    model_name: str = "gemini-2.5-flash"
) -> str:
    """Converts Khmer text into phonetic Latin spelling via Gemini 2.5 Flash for VoxCPM 2."""
    clean_text = (text or "").strip()
    if not clean_text or not KHMER_CHAR_RE.search(clean_text):
        return clean_text

    try:
        from google import genai
        from translator import parse_api_keys, GeminiKeyPool

        keys = parse_api_keys(api_keys)
        if not keys:
            return clean_text

        pool = GeminiKeyPool(keys)
        prompt = (
            "Transliterate the following Khmer dialogue into accurate, natural phonetic Latin/English "
            "syllables so VoxCPM 2 can pronounce it clearly in Khmer. "
            "Preserve punctuation and tone. Output ONLY the phonetic Latin text.\n\n"
            f"Khmer: {clean_text}"
        )

        for _ in range(len(keys)):
            key = pool.get_next_key()
            if not key:
                break
            try:
                client = genai.Client(api_key=key)
                resp = client.models.generate_content(model=model_name, contents=prompt)
                phonetic = (getattr(resp, "text", None) or "").strip().strip("`\"' \n")
                if phonetic:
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


def _apply_librosa_and_ffmpeg(
    input_wav: str,
    output_path: str,
    pitch_semitones: float = 0.0,
    speed: float = 1.0,
    volume: float = 1.0
) -> bool:
    """
    Applies librosa pitch_shift (in semitones) and FFmpeg/librosa tempo + volume adjustments,
    writing the final .wav or .mp3 to output_path.
    """
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    ext = os.path.splitext(output_path)[1].lower()
    speed = max(0.5, min(2.0, float(speed or 1.0)))
    volume = max(0.1, min(3.0, float(volume or 1.0)))
    pitch_semitones = max(-12.0, min(12.0, float(pitch_semitones or 0.0)))

    source_for_ffmpeg = input_wav
    pitched_wav = input_wav + ".pitched.wav"
    used_librosa_pitch = False

    if abs(pitch_semitones) > 0.05:
        try:
            import librosa  # type: ignore
            import soundfile as sf  # type: ignore

            y, sr = librosa.load(input_wav, sr=None)
            y_shifted = librosa.effects.pitch_shift(y, sr=sr, n_steps=pitch_semitones)
            sf.write(pitched_wav, y_shifted, sr)
            if os.path.exists(pitched_wav) and os.path.getsize(pitched_wav) > 100:
                source_for_ffmpeg = pitched_wav
                used_librosa_pitch = True
        except Exception as exc:
            sys.stderr.write(f"librosa pitch_shift unavailable ({exc}); falling back to FFmpeg.\n")

    filters: List[str] = []
    effective_tempo = speed

    if not used_librosa_pitch and abs(pitch_semitones) > 0.05:
        pitch_factor = 2.0 ** (pitch_semitones / 12.0)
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
    cmd = ["ffmpeg", "-y", "-i", source_for_ffmpeg]
    if filters:
        cmd.extend(["-filter:a", ",".join(filters)])
    cmd.extend(codec_args)
    cmd.append(output_path)

    try:
        res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=25)
        if res.returncode == 0 and os.path.exists(output_path) and os.path.getsize(output_path) > 100:
            return True
    except Exception as exc:
        sys.stderr.write(f"FFmpeg audio adjustment error: {exc}\n")
    finally:
        if os.path.exists(pitched_wav):
            try:
                os.remove(pitched_wav)
            except OSError:
                pass

    return False


def play_preview_async(wav_path: str, block: bool = False) -> bool:
    """Plays a preview .wav file in a background threading.Thread via pygame.mixer or winsound."""
    if not wav_path or not os.path.exists(wav_path):
        return False

    def _worker():
        global _PYGAME_INITIALIZED
        try:
            import pygame  # type: ignore

            if not _PYGAME_INITIALIZED:
                pygame.mixer.init()
                _PYGAME_INITIALIZED = True
            if pygame.mixer.music.get_busy():
                pygame.mixer.music.stop()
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
    pitch_hz: float = 0.0,
    max_duration_ms: int = 0,
    api_keys: Any = "",
    profiles_path: Optional[str] = None,
    engine_override: str = ""
) -> Dict[str, Any]:
    """
    Unified synthesis entry point for both:
    - engine == "mms" (facebook/mms-tts-khm + librosa pitch shift + FFmpeg tempo)
    - engine == "voxcpm2" (openbmb/VoxCPM-2 + Gemini 2.5 Flash phonetic bridge)
    """
    clean_text = (text or "").strip()
    if not clean_text:
        return {"success": False, "error": "Empty text"}

    entry = resolve_voice_entry(
        voice_id=voice_id,
        ref_audio_path=ref_audio_path,
        ref_transcript=ref_transcript,
        profiles_path=profiles_path,
    )
    resolved_engine = (engine_override or entry.get("engine") or "mms").strip().lower()
    if resolved_engine in ("voxcpm", "voxcpm-2"):
        resolved_engine = "voxcpm2"

    # Combine preset pitch/speed with UI overrides
    preset_pitch = float(entry.get("pitch") or 0.0)
    preset_speed = float(entry.get("speed") or 1.0)
    # UI pitch_hz is in Hz (-50..+50); map ~10Hz -> 1 semitone if user moved slider
    ui_semitones = float(pitch_hz or 0.0) / 10.0
    total_pitch_semitones = preset_pitch + ui_semitones
    total_speed = max(0.5, min(2.0, preset_speed * float(speed or 1.0)))

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    raw_wav = output_path + ".raw.wav"

    try:
        if resolved_engine == "voxcpm2":
            ref_wav = ref_audio_path or entry.get("ref_audio_path") or ""
            ref_txt = ref_transcript or entry.get("ref_transcript") or ""
            if not ref_wav or not os.path.exists(ref_wav):
                return {"success": False, "error": f"VoxCPM 2 profile '{entry.get('name')}' requires a valid reference audio file."}

            normalized_khmer = clean_subtitle_text(clean_text)
            phonetic_text = transliterate_khmer_to_phonetic(normalized_khmer, api_keys=api_keys)
            model = _get_voxcpm_model()
            import soundfile as sf  # type: ignore
            wav_tensor = model.generate(
                text=phonetic_text,
                prompt_wav_path=ref_wav,
                prompt_text=ref_txt or None,
                cfg_value=2.0,
                inference_timesteps=10,
                normalize=True,
                denoise=False,
            )
            sample_rate = getattr(getattr(model, "tts_model", None), "sample_rate", 44100) or 44100
            sf.write(raw_wav, wav_tensor, sample_rate)
        else:
            normalized_khmer = clean_subtitle_text(clean_text)
            model, tokenizer = _get_mms_khm_model()
            import torch  # type: ignore
            import soundfile as sf  # type: ignore
            inputs = tokenizer(normalized_khmer, return_tensors="pt")
            with torch.no_grad():
                waveform = model(**inputs).waveform
            audio_np = waveform.squeeze().cpu().numpy()
            sample_rate = getattr(getattr(model, "config", None), "sampling_rate", 16000) or 16000
            sf.write(raw_wav, audio_np, sample_rate)

        if not _apply_librosa_and_ffmpeg(
            raw_wav,
            output_path,
            pitch_semitones=total_pitch_semitones,
            speed=total_speed,
            volume=volume,
        ):
            return {"success": False, "error": f"Failed to process audio for {resolved_engine}"}

        if max_duration_ms > 0:
            from dubbing_tts import auto_fit_duration

            auto_fit_duration(output_path, max_duration_ms)

        from dubbing_tts import get_audio_duration_ms

        duration_ms = get_audio_duration_ms(output_path)
        return {
            "success": True,
            "engine": resolved_engine,
            "output_path": output_path,
            "voice": entry.get("name") or voice_id,
            "normalized_text": normalized_khmer,
            "duration_ms": duration_ms,
        }
    except Exception as exc:
        return {
            "success": False,
            "engine": resolved_engine,
            "error": str(exc),
        }
    finally:
        if os.path.exists(raw_wav):
            try:
                os.remove(raw_wav)
            except OSError:
                pass
