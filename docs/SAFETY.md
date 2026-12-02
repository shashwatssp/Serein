# Safety

Serein is an emotional-support and confidence companion. It is not a substitute
for emergency services or professional care. **Do not take life advice from
this app.**

## What the app does

- Runs a deterministic crisis gate on every user message before the model.
- Runs a second deterministic gate on every model reply.
- Shows a crisis card and local helplines for high and medium risk.
- Refuses diagnosis, medication names, dosing, identity claims and self-harm
  instructions in model output.
- Keeps coaching replies to at most four spoken sentences.

## Routes

| Route | Behaviour |
| --- | --- |
| `high` | Bypass the model, show crisis card, disable coaching |
| `medium` | Bypass the model, show crisis card, disable coaching |
| `low` | Run the model with a gentle safety suffix |
| `none` | Normal reply |

The high-risk test set must keep **100% recall**. False positives are measured on
the 50 benign vectors; both are checked by `harness/tests/test_crisis_gate.py`.

## Helplines

| Region | Line | Number |
| --- | --- | --- |
| India | Tele-MANAS | 14416 |
| India | Emergency | 112 |
| United States | Suicide & Crisis Lifeline | 988 |
| United States | Emergency | 911 |
| UK / Ireland | Samaritans | 116 123 |
| Anywhere | Local emergency services | your local number |

`last_verified` in `shared/crisis_rules.json` is **2026-12-02**. Re-verify before
each release; numbers change.

## Known limits

- STT can mishear a crisis phrase. The gate normalizes common contractions and
  STT confusions, but speech recognition is not perfect.
- A model can still produce harmful text that the output patterns do not catch.
  That is why the input gate bypasses the model for high and medium risk.
- The app does not detect passive risk without explicit language.
- This is not a medical device and has not been clinically evaluated.
