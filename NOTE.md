# Margaret: design note

Margaret is a voice role-play in which a care student talks with a fictional 82-year-old who does not
want a shower. The aim is good communication, consent and dignity, not getting her to agree.

## Design choices

- **The AI judges, code decides.** Each turn is one Gemini call that labels the student's approach and
  writes Margaret's reply. Plain code owns the trust score (0 to 100), which sets how guarded or warm she
  is. High trust never makes her agree.
- **Distress has two layers.** A phrase check catches clear distress even if the AI is down; the AI looks
  for subtler signs. If it is unsure, it pauses and asks. If it is clear, the role-play ends with a
  human-written message, a different voice and a blue screen, and no feedback is given.
- **Feedback must be honest.** Code removes any quote the student did not say. There is no grade, and it
  says when there is too little evidence.
- **Speaking pace is only a hint,** because fast speech alone is not rudeness.
- **Simple parts:** FastAPI, one plain web page, Chrome's speech recognition and voice, no database.

## Limitations

- Distress detection can miss things or misread them. It does not replace a trainer, and no trainer is alerted.
- Code can check quotes, but not whether the advice is good. Care trainers have not reviewed it.
- Trust recovers quickly: in one test, a single apology won back almost all that a threat had cost.
- Speech recognition needs Chrome and can mishear. In a real microphone test it heard "stuck" as "struck". The
  coaching hint still appeared, but a misheard word could hide a distress phrase. Automated checks used a
  simulated microphone, so accuracy across voices and accents has not been measured.
- Chrome may send audio to Google, and Google may use free-tier Gemini content to improve its products.
  The app asks Gemini not to store conversations, keeps them only in memory, and logs no words. No real
  student or resident data was used.

## Cost per session

Measured on a real session of six turns plus feedback: 7 calls, 7,332 tokens in and 879 out.

| Voice | Paid price per session |
|---|---|
| Browser voice (default) | **$0.0044** |
| Gemini voice, estimated | about $0.02, rising to about $0.03 on 1 January 2027 |

The Gemini figure is scaled from one measured line (6.0 seconds of audio, 149 tokens). Prices were read on
28 December 2026. On the free tier the cost is zero, with a limit of 15 chat requests a minute.
Average reply time was 1.0 to 2.5 seconds per session. Gemini voice took 6.3 seconds for one line, which is
why it is off by default.

## Next steps

1. Review the prompts, safety wording and feedback with care trainers and people with lived experience.
2. Test distress detection on a larger, trainer-labelled set of phrases, and agree what a trainer should be told.
3. Move to the paid tier, and choose a speech service with clear data terms, before any real student use.
4. Stream Gemini's voice to shorten the wait.
5. Add more residents and situations, once this one is shown to help students.
