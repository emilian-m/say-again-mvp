# Model card for thorsten (medium)

Copied from the official `rhasspy/piper-voices` model card for
`de/de_DE/thorsten/medium`.

Source: https://huggingface.co/rhasspy/piper-voices/raw/main/de/de_DE/thorsten/medium/MODEL_CARD

* Language: de_DE (German, Germany)
* Speakers: 1
* Quality: medium
* Sample rate: 22,050 Hz

## Dataset

* URL: https://github.com/thorstenMueller/Thorsten-Voice
* License: CC0

## Training

Finetuned from the `rdh` base model (medium quality, `nl_BE`, one Flemish
speaker, CC0), with MRD and SDP.

Default inference settings are `noise_scale` 0.5 and `noise_w` 0.333.

Requires Piper 1.5 or higher.
