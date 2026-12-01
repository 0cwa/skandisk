#!/usr/bin/env python3
"""Synthetic APKG fixtures for exact learner-audio extraction."""
import hashlib
import json
from io import BytesIO
from pathlib import Path
import tempfile
import unittest
import wave
from zipfile import ZIP_DEFLATED, ZipFile

from extract_anki_audio import AudioBuildError, anki_media_filenames, extract_anki_audio


def wav(label: bytes) -> bytes:
    frames = label or b"\x80"
    if len(frames) % 2:
        frames += b"\x80"
    output = BytesIO()
    with wave.open(output, "wb") as sample:
        sample.setnchannels(1)
        sample.setsampwidth(1)
        sample.setframerate(8000)
        sample.writeframes(frames)
    return output.getvalue()


class ExtractAnkiAudioTests(unittest.TestCase):
    def fixture(self, root: Path, mapping=None, payloads=None, entries=None):
        mapping = {"0": "one.wav", "1": "two.wav"} if mapping is None else mapping
        payloads = {"0": wav(b"one"), "1": wav(b"two")} if payloads is None else payloads
        entries = [
            {"candidate_id": "fixture-one", "audio_filename": "one.wav", "audio_url": "./media/one.wav"},
            {"candidate_id": "fixture-two", "audio_filename": "two.wav"},
        ] if entries is None else entries
        apkg = root / "fixture.apkg"
        with ZipFile(apkg, "w", ZIP_DEFLATED) as archive:
            archive.writestr("media", json.dumps(mapping))
            for index, data in payloads.items():
                archive.writestr(index, data)
        curriculum = root / "curriculum.json"
        curriculum.write_text(json.dumps({"entries": entries}), encoding="utf-8")
        return apkg, curriculum

    def test_extracts_exact_wavs_and_preserves_baseline_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            apkg, curriculum = self.fixture(root)
            self.assertEqual(anki_media_filenames(apkg), {"one.wav", "two.wav"})
            media = root / "site" / "media"
            media.mkdir(parents=True)
            baseline = media / "baseline.wav"
            baseline.write_bytes(wav(b"baseline"))

            result = extract_anki_audio(apkg, curriculum, media)

            self.assertEqual(result, {"referenced_wav_files": 2, "written_wav_files": 2,
                                      "preserved_identical_files": 0, "audio_bytes": 96,
                                      "versioned_media_mapping_sha256": None})
            self.assertEqual((media / "one.wav").read_bytes(), wav(b"one"))
            self.assertEqual((media / "two.wav").read_bytes(), wav(b"two"))
            self.assertEqual(baseline.read_bytes(), wav(b"baseline"))
            self.assertEqual({path.name for path in media.iterdir()}, {"baseline.wav", "one.wav", "two.wav"})
            self.assertEqual(extract_anki_audio(apkg, curriculum, media)["written_wav_files"], 0)

    def test_versioned_media_mapping_restores_stable_site_names_and_binds_hashes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            entries = [
                {"candidate_id": "fixture-one", "audio_filename": "one.wav", "audio_url": "./media/one.wav"},
                {"candidate_id": "fixture-two", "audio_filename": "two.wav", "audio_url": "./media/two.wav"},
            ]
            apkg = root / "versioned.apkg"
            payloads = {"0": wav(b"one"), "1": wav(b"two")}
            with ZipFile(apkg, "w", ZIP_DEFLATED) as archive:
                archive.writestr("media", json.dumps({"0": "one-piper-v1.wav", "1": "two-piper-v1.wav"}))
                for index, data in payloads.items():
                    archive.writestr(index, data)
            curriculum = root / "curriculum.json"
            curriculum.write_text(json.dumps({"entries": entries}), encoding="utf-8")
            media_mapping = {
                "schema": "skandisk_piper_media_mapping_v1",
                "curriculum_sha256": hashlib.sha256(curriculum.read_bytes()).hexdigest(),
                "entries": [
                    {"candidate_id": "fixture-one", "source_filename": "one.wav",
                     "package_filename": "one-piper-v1.wav", "sha256": hashlib.sha256(payloads["0"]).hexdigest()},
                    {"candidate_id": "fixture-two", "source_filename": "two.wav",
                     "package_filename": "two-piper-v1.wav", "sha256": hashlib.sha256(payloads["1"]).hexdigest()},
                ],
            }
            mapping_path = root / "media-mapping.json"
            mapping_path.write_text(json.dumps(media_mapping), encoding="utf-8")
            output = root / "site/media"
            result = extract_anki_audio(apkg, curriculum, output, mapping_path)
            self.assertEqual(result["referenced_wav_files"], 2)
            self.assertEqual(result["written_wav_files"], 2)
            self.assertEqual(result["versioned_media_mapping_sha256"], hashlib.sha256(mapping_path.read_bytes()).hexdigest())
            self.assertEqual((output / "one.wav").read_bytes(), payloads["0"])
            self.assertEqual((output / "two.wav").read_bytes(), payloads["1"])
            media_mapping["entries"][0]["sha256"] = "0" * 64
            mapping_path.write_text(json.dumps(media_mapping), encoding="utf-8")
            with self.assertRaisesRegex(AudioBuildError, "digest differs"):
                extract_anki_audio(apkg, curriculum, root / "other/media", mapping_path)

    def test_extracts_full_synthetic_1900_file_map(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            mapping = {str(index): f"fixture-{index:04d}.wav" for index in range(1900)}
            payloads = {str(index): wav(str(index).encode()) for index in range(1900)}
            entries = [{"candidate_id": f"fixture-{index:04d}", "audio_filename": name}
                       for index, name in enumerate(mapping.values())]
            apkg, curriculum = self.fixture(root, mapping, payloads, entries)
            names = anki_media_filenames(apkg)
            self.assertEqual(len(names), 1900)
            media = root / "media"
            result = extract_anki_audio(apkg, curriculum, media)
            self.assertEqual(result["referenced_wav_files"], 1900)
            self.assertEqual(result["written_wav_files"], 1900)
            self.assertEqual(len(list(media.iterdir())), 1900)

    def test_empty_audio_fields_are_normal_no_audio_cases(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            apkg, curriculum = self.fixture(root, mapping={}, payloads={}, entries=[
                {"candidate_id": "fixture-no-audio", "audio_filename": "", "audio_url": ""},
            ])
            result = extract_anki_audio(apkg, curriculum, root / "media")
            self.assertEqual(result["referenced_wav_files"], 0)
            self.assertEqual(result["written_wav_files"], 0)

    def test_rejects_missing_duplicate_and_out_of_scope_matches_before_writing(self):
        cases = [
            ({"0": "one.wav"}, {"0": wav(b"one")}, "missing"),
            ({"0": "one.wav", "1": "one.wav", "2": "two.wav"},
             {"0": wav(b"one"), "1": wav(b"duplicate"), "2": wav(b"two")}, "duplicate filenames"),
            ({"0": "one.wav", "1": "two.wav", "2": "extra.wav"},
             {"0": wav(b"one"), "1": wav(b"two"), "2": wav(b"extra")}, "outside the curriculum"),
        ]
        for mapping, payloads, message in cases:
            with self.subTest(message=message), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                apkg, curriculum = self.fixture(root, mapping, payloads)
                media = root / "site" / "media"
                with self.assertRaisesRegex(AudioBuildError, message):
                    extract_anki_audio(apkg, curriculum, media)
                self.assertFalse(media.exists())

    def test_rejects_unsafe_names_invalid_wave_and_duplicate_zip_members(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            apkg, curriculum = self.fixture(root, {"0": "../one.wav"}, {"0": wav(b"one")})
            with self.assertRaisesRegex(AudioBuildError, "safe WAV basenames"):
                extract_anki_audio(apkg, curriculum, root / "media")

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            apkg, curriculum = self.fixture(root, payloads={"0": b"not a wave", "1": wav(b"two")})
            with self.assertRaisesRegex(AudioBuildError, "complete WAV"):
                extract_anki_audio(apkg, curriculum, root / "media")
            self.assertFalse((root / "media").exists())

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            apkg, curriculum = self.fixture(root, payloads={"0": wav(b"truncated")[:-2], "1": wav(b"two")})
            with self.assertRaisesRegex(AudioBuildError, "WAV data is truncated"):
                extract_anki_audio(apkg, curriculum, root / "media")
            self.assertFalse((root / "media").exists())

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            apkg, curriculum = self.fixture(root)
            with ZipFile(apkg, "a", ZIP_DEFLATED) as archive:
                archive.writestr("0", wav(b"duplicate member"))
            with self.assertRaisesRegex(AudioBuildError, "duplicate mapped media members"):
                extract_anki_audio(apkg, curriculum, root / "media")
            self.assertFalse((root / "media").exists())

    def test_rejects_ambiguous_curriculum_and_baseline_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            entries = [
                {"candidate_id": "one", "audio_filename": "one.wav"},
                {"candidate_id": "two", "audio_url": "./media/one.wav"},
            ]
            apkg, curriculum = self.fixture(root, entries=entries)
            with self.assertRaisesRegex(AudioBuildError, "more than one curriculum entry"):
                extract_anki_audio(apkg, curriculum, root / "media")

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            apkg, curriculum = self.fixture(root)
            media = root / "media"
            media.mkdir()
            (media / "one.wav").write_bytes(wav(b"baseline differs"))
            with self.assertRaisesRegex(AudioBuildError, "overwrite different baseline"):
                extract_anki_audio(apkg, curriculum, media)
            self.assertEqual((media / "one.wav").read_bytes(), wav(b"baseline differs"))
            self.assertFalse((media / "two.wav").exists())


if __name__ == "__main__":
    unittest.main()
