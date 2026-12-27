#!/usr/bin/env python3
"""Check published phrases against the live course, v2 heads and silent MP3 decoding."""
from array import array
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
import wave

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_practice_audio as audio


class PracticeAudioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads((audio.OUTPUT / "manifest.json").read_bytes())
        cls.clips = cls.manifest["clips"]
        cls.turns = cls.manifest["cafeTurns"]
        cls.all_clips = [*cls.clips.values(), *cls.turns]
        cls.dictionary = json.loads(audio.v2.V2_DICT.read_bytes())
        cls.entries = {e["id"]: e for e in cls.dictionary["entries"]}

    def test_course_coverage_and_held_out_answers(self):
        # Use the course's own variant expansion and spelling normalization.
        course = json.loads(subprocess.check_output(["node", "--input-type=module", "-e", """
            import {readFileSync} from 'node:fs';
            import {scenes, probes} from './scenes.mjs';
            import {expand, normalized} from './course.mjs';
            const {entries} = JSON.parse(readFileSync('../data/v2-dictionary.json'));
            const bank = {entries: new Map(entries.map(e => [e.id, e]))};
            const reserved = [
              ...Object.values(scenes).flatMap(s => [...expand(bank, s.transfer), ...expand(bank, s.challenge)]),
              ...Object.values(probes).flatMap(p => [p.answer, ...p.reading, ...p.transfer.flat()]),
            ].map(s => normalized(s));
            const {clips, cafeTurns} = JSON.parse(readFileSync('audio/manifest.json'));
            const leaks = [...Object.values(clips), ...cafeTurns].map(c => c.text)
              .filter(text => reserved.includes(normalized(text)));
            console.log(JSON.stringify({ids: Object.keys(scenes), cafe: scenes.cafe, compare: scenes.compare, leaks}));
        """], cwd=audio.OUTPUT.parent))
        self.assertEqual(course["leaks"], [])
        self.assertEqual(len(self.clips), 21)
        self.assertEqual(set(self.clips), set(course["ids"]))
        self.assertEqual(self.clips["cafe"]["text"], course["cafe"]["build"])
        self.assertEqual(self.clips["compare"]["text"], course["compare"]["dialogue"][0])
        self.assertEqual([turn["text"] for turn in self.turns], course["cafe"]["dialogue"])
        self.assertEqual(self.turns[1], self.clips["cafe"])
        self.assertEqual(self.turns[1]["text"], "Te med melk, takk.")
        self.assertEqual(self.turns[1]["prompt"], "[[ ˈteː ˈmeː ˈmɛlk, ˈtɑk. ]]")

    def test_exact_v2_forms_and_contextual_senses(self):
        self.assertEqual(self.manifest["source_commit"], self.dictionary["source_commit"])
        for clip in self.all_clips:
            with self.subTest(text=clip["text"]):
                words = clip["words"]
                self.assertEqual(" ".join(w["form"] for w in words),
                                 clip["text"].lower().replace(",", "").rstrip(".!?"))
                for word in words:
                    entry = self.entries[word["id"]]
                    head, = [a for a in entry["af"] if a["f"] == word["form"]]
                    self.assertEqual(head["ipa"], word["ipa"])
                    self.assertEqual(head["sl"][word["slot"]], word["form"])
        for key, index, cid, ipa in [
            ("note", 1, "c_6504782f8a", "ɪˈmoː.rən"),  # tomorrow, not morning
            ("time", 1, "c_9b333fe90f", "ˈtiː.mə"),    # an hour
            ("people", 4, "c_2cd4337856", "ˈjeːr"),   # plural object
            ("vis", 1, "c_9944b29ddf", "ˈviːs"),       # wise
            ("row", 3, "c_438f443443", "ˈrɛ.kə"),      # physical row, alternative to rad
            ("again", 1, "c_42d75ab7ef", "ɪˈjɛn"),     # alternative to atter
        ]:
            word = self.clips[key]["words"][index]
            self.assertEqual((word["id"], word["ipa"]), (cid, ipa))

    def test_no_guessing_from_inflections_names_or_homographs(self):
        for text, role in [("Kommer?", "c_e2a9f736fb.present"), ("Leser?", "c_8128e547df.present"),
                           ("Et.", "c_03968a1de5.neuter"), ("Vis!", "c_f7ce6ae454.imperative"),
                           ("Du?", "c_d9c26afeac.object"), ("Hej, Liv!", "c_f71c4608c3.base")]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                audio.utterance(self.entries, text, role)

    def test_published_bytes_and_file_set(self):
        audio.verify()
        self.assertEqual(len({c["file"] for c in self.all_clips}), 24)
        self.assertEqual(len({c["sha256"] for c in self.all_clips}), 24)
        for clip in self.all_clips:
            self.assertRegex(clip["file"], r"^[a-z0-9-]+\.mp3$")
            data = (audio.OUTPUT / clip["file"]).read_bytes()
            self.assertEqual(clip["bytes"], len(data))
            self.assertEqual(clip["sha256"], hashlib.sha256(data).hexdigest())

    @unittest.skipUnless(shutil.which("ffmpeg"), "Silent decoding requires FFmpeg")
    def test_decode_without_resampling_or_playback(self):
        for path in sorted(audio.OUTPUT.glob("*.mp3")):
            with self.subTest(file=path.name):
                wav = subprocess.check_output([
                    "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-f", "mp3", "-i", str(path),
                    "-c:a", "pcm_s16le", "-f", "wav", "pipe:1",
                ])
                with wave.open(io.BytesIO(wav)) as stream:
                    self.assertEqual((stream.getframerate(), stream.getnchannels(), stream.getsampwidth()),
                                     (22050, 1, 2))
                    samples = array("h", stream.readframes(22050 * 10))
                if sys.byteorder != "little":
                    samples.byteswap()
                self.assertTrue(0.6 < len(samples) / 22050 < 5)
                peak = max(map(abs, samples))
                self.assertTrue(1000 < peak < 32767, peak)
                self.assertGreater(sum(x*x for x in samples) / len(samples), 300**2)


if __name__ == "__main__":
    unittest.main()
