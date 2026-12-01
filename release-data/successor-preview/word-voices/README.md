# Skandisk word voice comparisons

These archives supply optional synthetic voice comparisons in the web word details. Each compares the same proposed Skandisk IPA through the pinned Swedish NST medium and Danish Talesyntese medium voices. The existing Norwegian Talesyntese reading is the third option. Identical IPA targets share a clip within a voice.

Rebuild with the versions in `scripts/piper-pronunciation-requirements.lock` and the FFmpeg encoder recorded in the manifest.

```sh
python scripts/render_word_voice_comparisons.py \
  --curriculum release-data/successor-preview/curriculum-5b58178b30f22809b3dd25846ab3d77c0308ad64f24a20c6e30bd0f7035cdcf7.json \
  --swedish-model /path/to/sv_SE-nst-medium.onnx \
  --danish-model /path/to/da_DK-talesyntese-medium.onnx \
  --output /path/to/fresh-output
```

Place the matching `.onnx.json` beside each ONNX model. The renderer checks both model and config hashes. It uses direct IPA input, with `g` encoded as `ɡ` for these two voices. The manifest binds the source curriculum digest, each candidate ID, and the exact encoded clip bytes. The site packager verifies coverage, archive membership and file digests before serving the clips. Randomized synthesis can change encoded bytes across renders.

For model attribution and upstream terms, see the [Piper comparison source notes](../../../learner-site/downloads/successor/SOURCE_ATTRIBUTION.md#synthetic-pronunciation-audio). The Swedish voice uses KBLab's Swedish NST training data. The Danish voice is used here for noncommercial speech-synthesis comparison and inherits a Lessac research-data training base. The clips are illustrative and their realized pronunciations are unverified.
