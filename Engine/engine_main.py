"""
SNA-Dubber Engine: Main CLI Dispatcher
Entry point for C# WPF application to invoke Python AI & Audio capabilities via JSON IPC.
"""

import os
import sys
import json
import argparse
import subprocess
from importlib.metadata import version as package_version

if sys.platform.startswith("win"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
        sys.stdin.reconfigure(encoding="utf-8")
    except Exception:
        pass

# Ensure bundled Tools directory (containing ffmpeg.exe) is in PATH
tools_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "Tools"))
if os.path.exists(tools_dir) and tools_dir not in os.environ.get("PATH", ""):
    os.environ["PATH"] = tools_dir + os.pathsep + os.environ.get("PATH", "")

# Lazy imports per action so MMS/VoxCPM2 preview never fails on unrelated missing packages.

def check_environment() -> dict:
    """Verifies that Python, FFmpeg, and dependencies are operational."""
    ffmpeg_ok = False
    ffmpeg_ver = "Not found"
    try:
        res = subprocess.run(["ffmpeg", "-version"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        ffmpeg_ok = res.returncode == 0
        if ffmpeg_ok:
            ffmpeg_ver = res.stdout.splitlines()[0] if res.stdout else "Available"
    except Exception as e:
        ffmpeg_ver = str(e)

    genai_ok = False
    try:
        import google.genai
        genai_ok = True
    except Exception:
        genai_ok = False

    edge_tts_ok = False
    edge_tts_version = "Not installed"
    edge_tts_compatible = False
    try:
        import edge_tts
        edge_tts_ok = True
        edge_tts_version = package_version("edge-tts")
        version_parts = tuple(int(part) for part in edge_tts_version.split(".")[:3])
        edge_tts_compatible = version_parts >= (7, 3, 1)
    except Exception:
        edge_tts_ok = False

    sec_ms_gec_version = "Unknown"
    if edge_tts_ok:
        try:
            from edge_tts.constants import SEC_MS_GEC_VERSION
            sec_ms_gec_version = SEC_MS_GEC_VERSION
        except Exception:
            pass

    return {
        "status": "ready" if (ffmpeg_ok and edge_tts_compatible) else "degraded",
        "python_version": sys.version,
        "ffmpeg_available": ffmpeg_ok,
        "ffmpeg_version": ffmpeg_ver,
        "google_genai_available": genai_ok,
        "edge_tts_available": edge_tts_ok,
        "edge_tts_version": edge_tts_version,
        "edge_tts_compatible": edge_tts_compatible,
        "sec_ms_gec_version": sec_ms_gec_version,
        "voices": ["km-KH-PisethNeural", "km-KH-SreymomNeural"]
    }

def main():
    parser = argparse.ArgumentParser(description="SNA-Dubber AI Engine")
    parser.add_argument("--action", required=True, help="Action name to execute")
    parser.add_argument("--payload", default="", help="JSON string payload or path to JSON file")
    args = parser.parse_args()

    payload_data = {}
    if args.payload:
        if os.path.exists(args.payload):
            try:
                with open(args.payload, "rb") as f:
                    raw_b = f.read()
                    if raw_b.startswith(b"\xef\xbb\xbf"):
                        raw_b = raw_b[3:]
                    payload_data = json.loads(raw_b.decode("utf-8", errors="replace"))
            except Exception as e:
                sys.stderr.write(f"Payload file read error: {e}\n")
        else:
            try:
                raw_str = args.payload.lstrip("\ufeff")
                payload_data = json.loads(raw_str)
            except Exception:
                pass

    action = args.action.lower()
    if action != "daemon" and not payload_data and not sys.stdin.isatty():
        try:
            if hasattr(sys.stdin, "buffer"):
                raw_stdin = sys.stdin.buffer.read()
            else:
                raw_stdin = sys.stdin.read().encode("utf-8")
            if raw_stdin.startswith(b"\xef\xbb\xbf"):
                raw_stdin = raw_stdin[3:]
            payload_data = json.loads(raw_stdin.decode("utf-8", errors="replace"))
        except Exception:
            pass

    response = {"success": False, "action": action}

    try:
        if action == "ping":
            response = {"success": True, "action": "ping", "data": check_environment()}

        elif action == "transcribe":
            from transcriber import transcribe_video
            video_path = payload_data.get("video_path", "")
            api_key = payload_data.get("api_keys") or payload_data.get("api_key", "")
            model_name = payload_data.get("model_name", "gemini-3.5-flash-lite")
            segments = transcribe_video(video_path, api_key, model_name)
            response = {"success": True, "action": "transcribe", "segments": segments}

        elif action == "translate":
            from translator import translate_dialogue_batch
            dialogue = payload_data.get("dialogue", [])
            api_key = payload_data.get("api_keys") or payload_data.get("api_key", "")
            context = payload_data.get("context", "")
            model_name = payload_data.get("model_name", "gemini-3.5-flash-lite")
            translated, usage = translate_dialogue_batch(dialogue, api_key, context, model_name, return_usage=True)
            response = {"success": True, "action": "translate", "dialogue": translated, "usage": usage}

        elif action == "regenerate_line":
            from translator import regenerate_single_line
            chinese = payload_data.get("chinese", "")
            api_key = payload_data.get("api_key", "")
            speaker = payload_data.get("speaker", "Character")
            emotion = payload_data.get("emotion", "Normal")
            scene_context = payload_data.get("scene_context", "")
            model = payload_data.get("model_name", "gemini-3.5-flash-lite")
            res = regenerate_single_line(chinese, api_key, speaker, emotion, scene_context, model)
            response = {"success": True, "action": "regenerate_line", "result": res}

        elif action == "tts_single":
            from dubbing_tts import synthesize_sentence
            from voxcpm_tts import play_preview_async
            text = payload_data.get("text", "")
            output_path = payload_data.get("output_path", "")
            voice_id = payload_data.get("voice_id", "piset")
            speed = float(payload_data.get("speed", 1.0))
            volume = float(payload_data.get("volume", 1.0))
            pitch = int(payload_data.get("pitch", 0))
            max_dur = int(payload_data.get("max_duration_ms", 0) or 0)
            engine = payload_data.get("engine", "edge")
            ref_audio_path = payload_data.get("ref_audio_path", "")
            ref_transcript = payload_data.get("ref_transcript", "")
            api_keys = payload_data.get("api_keys") or payload_data.get("api_key", "")
            profiles_path = payload_data.get("profiles_path")
            res = synthesize_sentence(
                text, output_path, voice_id, speed, volume, pitch, max_dur,
                engine=engine,
                ref_audio_path=ref_audio_path,
                ref_transcript=ref_transcript,
                api_keys=api_keys,
                profiles_path=profiles_path,
            )
            if res.get("success") and payload_data.get("play_preview"):
                play_preview_async(output_path, block=bool(payload_data.get("block_playback", False)))
            response = {"success": res.get("success", False), "action": "tts_single", "data": res}

        elif action == "voxcpm_preview":
            from voxcpm_tts import synthesize_voxcpm_sentence, play_preview_async
            text = payload_data.get("text", "")
            output_path = payload_data.get("output_path", "")
            voice_id = payload_data.get("voice_id", "")
            ref_audio_path = payload_data.get("ref_audio_path", "")
            ref_transcript = payload_data.get("ref_transcript", "")
            speed = float(payload_data.get("speed", 1.0))
            volume = float(payload_data.get("volume", 1.0))
            pitch = int(payload_data.get("pitch", 0))
            api_keys = payload_data.get("api_keys") or payload_data.get("api_key", "")
            profiles_path = payload_data.get("profiles_path")
            engine_override = payload_data.get("engine", "")
            res = synthesize_voxcpm_sentence(
                text=text,
                output_path=output_path,
                voice_id=voice_id,
                ref_audio_path=ref_audio_path,
                ref_transcript=ref_transcript,
                speed=speed,
                volume=volume,
                pitch_hz=pitch,
                api_keys=api_keys,
                profiles_path=profiles_path,
                engine_override=engine_override,
            )
            if res.get("success") and payload_data.get("play_preview", True):
                play_preview_async(output_path, block=bool(payload_data.get("block_playback", False)))
            response = {"success": res.get("success", False), "action": "voxcpm_preview", "data": res}

        elif action == "tts_batch":
            from dubbing_tts import synthesize_batch
            dialogue = payload_data.get("dialogue", [])
            output_dir = payload_data.get("output_dir", "")
            default_voice = payload_data.get("default_voice", "piset")
            engine = payload_data.get("engine", "edge")
            api_keys = payload_data.get("api_keys") or payload_data.get("api_key", "")
            profiles_path = payload_data.get("profiles_path")
            res = synthesize_batch(
                dialogue, output_dir, default_voice,
                engine=engine, api_keys=api_keys, profiles_path=profiles_path
            )
            response = {"success": True, "action": "tts_batch", "results": res}

        elif action == "separate_audio":
            from audio_separator import separate_audio_tracks
            video_path = payload_data.get("video_path", "")
            output_dir = payload_data.get("output_dir", "")
            res = separate_audio_tracks(video_path, output_dir)
            response = {"success": res.get("success", False), "action": "separate_audio", "data": res}

        elif action == "generate_social":
            from social_metadata import generate_social_copy
            title = payload_data.get("movie_title", "Chinese Movie")
            summary = payload_data.get("summary", "")
            api_key = payload_data.get("api_key", "")
            genre = payload_data.get("genre", "Drama")
            model = payload_data.get("model_name", "gemini-2.5-flash")
            res = generate_social_copy(title, summary, api_key, genre, model)
            response = {"success": res.get("success", False), "action": "generate_social", "data": res.get("data")}

        elif action == "daemon":
            # Persistent warm TTS worker: keeps facebook/mms-tts-khm loaded in RAM across requests
            os.environ["TQDM_DISABLE"] = "1"
            os.environ["TRANSFORMERS_VERBOSITY"] = "error"
            from voxcpm_tts import _get_mms_khm_model, synthesize_voxcpm_sentence
            try:
                _get_mms_khm_model()
            except Exception:
                pass
            print(json.dumps({"success": True, "action": "daemon_ready"}, ensure_ascii=False), flush=True)
            for raw_line in sys.stdin:
                line = raw_line.lstrip("\ufeff").strip()
                if not line:
                    continue
                try:
                    req = json.loads(line)
                    if req.get("action") == "ping":
                        print(json.dumps({"success": True, "action": "ping"}, ensure_ascii=False), flush=True)
                        continue
                    if req.get("action") == "quit":
                        break
                    res = synthesize_voxcpm_sentence(
                        text=req.get("text", ""),
                        output_path=req.get("output_path", ""),
                        voice_id=req.get("voice_id", ""),
                        ref_audio_path=req.get("ref_audio_path", ""),
                        ref_transcript=req.get("ref_transcript", ""),
                        speed=float(req.get("speed", 1.0)),
                        volume=float(req.get("volume", 1.0)),
                        pitch_hz=float(req.get("pitch", 0)),
                        max_duration_ms=int(req.get("max_duration_ms", 0) or 0),
                        api_keys=req.get("api_keys", ""),
                        profiles_path=req.get("profiles_path"),
                        engine_override=req.get("engine", ""),
                    )
                    print(json.dumps({"success": res.get("success", False), "action": req.get("action", "voxcpm_preview"), "data": res}, ensure_ascii=False), flush=True)
                except Exception as req_err:
                    print(json.dumps({"success": False, "error": str(req_err)}, ensure_ascii=False), flush=True)
            return

        else:
            response = {"success": False, "error": f"Unknown action: {action}"}

    except Exception as e:
        response = {"success": False, "error": str(e)}

    # Output strictly UTF-8 JSON
    print(json.dumps(response, ensure_ascii=False))
    sys.stdout.flush()

if __name__ == "__main__":
    main()
