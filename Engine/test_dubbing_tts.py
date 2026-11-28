import os
import subprocess
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from Engine import dubbing_tts


class FakeCommunicate:
    def __init__(self, fail_with_partial_output=False):
        self.fail_with_partial_output = fail_with_partial_output

    async def save(self, output_path):
        if self.fail_with_partial_output:
            with open(output_path, "wb") as audio_file:
                audio_file.write(b"partial audio")
            raise OSError("temporary connection failure")
        with open(output_path, "wb") as audio_file:
            audio_file.write(b"valid audio" * 20)


class SynthesizeTierTests(unittest.IsolatedAsyncioTestCase):
    async def test_retries_transient_failure_and_replaces_partial_audio(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = os.path.join(temp_dir, "line.mp3")
            communicate = [
                FakeCommunicate(fail_with_partial_output=True),
                FakeCommunicate(),
            ]
            with patch.object(
                dubbing_tts.edge_tts,
                "Communicate",
                side_effect=communicate,
            ) as create_communicate, patch.object(
                dubbing_tts.asyncio,
                "sleep",
                new_callable=AsyncMock,
            ):
                succeeded = await dubbing_tts._synthesize_tier(
                    "hello",
                    output_path,
                    "km-KH-PisethNeural",
                    {},
                    "test",
                )

            self.assertTrue(succeeded)
            self.assertEqual(create_communicate.call_count, 2)
            with open(output_path, "rb") as audio_file:
                self.assertEqual(audio_file.read(), b"valid audio" * 20)

    async def test_failed_attempts_remove_partial_output(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = os.path.join(temp_dir, "line.mp3")
            with patch.object(
                dubbing_tts.edge_tts,
                "Communicate",
                side_effect=OSError("service unavailable"),
            ), patch.object(
                dubbing_tts.asyncio,
                "sleep",
                new_callable=AsyncMock,
            ):
                succeeded = await dubbing_tts._synthesize_tier(
                    "hello",
                    output_path,
                    "km-KH-PisethNeural",
                    {},
                    "test",
                )

            self.assertFalse(succeeded)
            self.assertFalse(os.path.exists(output_path))


class AutoFitDurationTests(unittest.TestCase):
    def test_speeds_up_only_overlong_audio_and_chains_tempo_filters(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = os.path.join(temp_dir, "line.mp3")
            with open(output_path, "wb") as audio_file:
                audio_file.write(b"natural audio")

            def fit_audio(command, **_kwargs):
                with open(command[-1], "wb") as audio_file:
                    audio_file.write(b"fitted audio")
                return subprocess.CompletedProcess(command, 0)

            with patch.object(
                dubbing_tts,
                "get_audio_duration_ms",
                side_effect=[3000, 1000],
            ), patch.object(
                dubbing_tts.subprocess,
                "run",
                side_effect=fit_audio,
            ) as run_ffmpeg:
                fitted = dubbing_tts.auto_fit_duration(output_path, 1000)

            self.assertTrue(fitted)
            filter_index = run_ffmpeg.call_args.args[0].index("-filter:a")
            self.assertEqual(
                run_ffmpeg.call_args.args[0][filter_index + 1],
                "atempo=2.0,atempo=1.530",
            )
            with open(output_path, "rb") as audio_file:
                self.assertEqual(audio_file.read(), b"fitted audio")

    def test_keeps_normal_speed_when_audio_fits(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = os.path.join(temp_dir, "line.mp3")
            with open(output_path, "wb") as audio_file:
                audio_file.write(b"natural audio")

            with patch.object(dubbing_tts, "get_audio_duration_ms", return_value=1000), patch.object(
                dubbing_tts.subprocess,
                "run",
            ) as run_ffmpeg:
                fitted = dubbing_tts.auto_fit_duration(output_path, 1200)

            self.assertTrue(fitted)
            run_ffmpeg.assert_not_called()
            with open(output_path, "rb") as audio_file:
                self.assertEqual(audio_file.read(), b"natural audio")

    def test_batch_passes_the_actual_available_time_window(self):
        dialogue = [
            {"id": "first", "start_ms": 1000, "end_ms": 1500, "khmer_text": "first"},
            {"id": "second", "start_ms": 1200, "end_ms": 1600, "khmer_text": "second"},
        ]
        with tempfile.TemporaryDirectory() as output_dir, patch.object(
            dubbing_tts,
            "synthesize_sentence",
            return_value={"success": True},
        ) as synthesize:
            dubbing_tts.synthesize_batch(dialogue, output_dir)

        self.assertEqual(synthesize.call_args_list[0].kwargs["max_duration_ms"], 100)


if __name__ == "__main__":
    unittest.main()
