# Word voice comparisons

These archives provide the optional Swedish and Danish Piper text-to-speech clips shown in word details alongside the default Norwegian voice. All three voices read the same Skandisk IPA, and words with identical IPA share a clip within each voice.

To rebuild, use the pinned dependencies in `scripts/piper-pronunciation-requirements.lock` and the FFmpeg version recorded in `manifest.json`:

```sh
python scripts/render_word_voice_comparisons.py \
  --curriculum release-data/successor-preview/curriculum-5b58178b30f22809b3dd25846ab3d77c0308ad64f24a20c6e30bd0f7035cdcf7.json \
  --swedish-model /path/to/sv_SE-nst-medium.onnx \
  --danish-model /path/to/da_DK-talesyntese-medium.onnx \
  --output /path/to/fresh-output
```

Put the matching `.onnx.json` next to each `.onnx` model. The script checks model and config hashes and maps `g` to `ɡ` for the Swedish and Danish configs. Because Piper synthesis has randomness, re-rendering can produce slightly different bytes.

For voice licenses and model cards, see [SOURCE_ATTRIBUTION.md](../../../learner-site/downloads/successor/SOURCE_ATTRIBUTION.md#synthetic-pronunciation-audio). The Danish voice inherits a research-only Lessac base and is included here for noncommercial comparison only.
