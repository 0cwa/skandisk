# Practise Skandisk

[Open Practice](https://skandisk.org/practice/) and choose **Start practising** on **Today**.
Introduce yourself to a neighbour, work out which drink needs milk, then write when you'll arrive.
Try answering before asking for a hint. After **Pause**, return to **Today** to continue.

Skandisk is experimental. Native listeners haven't validated the meanings, pronunciations or synthetic speech.

Choose an instruction language in [Settings](https://skandisk.org/practice/#settings) or start below. Topic order, examples and feedback vary by course.

| Learn through | What to try |
| --- | --- |
| [English](https://skandisk.org/practice/?lang=en) | *Jeg har tid* means I have time. *Jeg har en time* means I have an hour. |
| [Svenska](https://skandisk.org/practice/?lang=sv) | Skandisk *by* means a town. Use *landsby* for a village. |
| [Dansk](https://skandisk.org/practice/?lang=da) | *Morgenmad* and *frukost* both mean breakfast. Danish *frokost* at midday is *lunch*. |
| [Norsk (bokmål)](https://skandisk.org/practice/?lang=nb) | *Rekke* can mean to pass something (*rakte*) or to be enough (*rakk*). As a noun it can describe a row or a series. |
| [Skandisk](https://skandisk.org/practice/?lang=project) | Follow changes of speaker, choose between two Skandisk explanations and supply a missing word in context. |

Set spelling separately to **å æ ø** or **å ä ö**. Skandisk accepts both *bøker* and *böker*. Keep accents and word boundaries.
The [learning guide](https://skandisk.org/#learn/first-words) and [full dictionary](https://skandisk.org/dictionary.html) remain available.
Practice can skip word tiles for lessons you've completed in this browser. Your guide history stays intact.

## Choose a task

- **[Course](https://skandisk.org/practice/#course)** offers 21 situations linked to 14 grammar lessons. Read a dialogue, build a sentence, listen for a word, fill a gap and use the pattern in another situation.
- **[Check my starting point](https://skandisk.org/practice/#placement)** tests the three opening situations. Move ahead in each by getting reading, listening and writing right without help. Skipping listening keeps that situation in your path.
- **[Read and reply](https://skandisk.org/practice/#read)** in Course has four original exchanges about [coffee plans](https://skandisk.org/practice/#read/invitation), [mixed-up drinks](https://skandisk.org/practice/#read/cups), [a pickup](https://skandisk.org/practice/#read/pickup) and [library books](https://skandisk.org/practice/#read/library). Answer two guided questions, then write and revise a private reply using the example and checklist. The app saves no reply text and awards no independent review credit here.
- **[Words](https://skandisk.org/practice/#words)** lets you search by meaning, spelling or inflected form. Open a word for exercises. The four translation courses flag what you might misread or a listener might misunderstand.

### Listen and speak

Try [Pronunciation](https://skandisk.org/practice/#sounds) to distinguish pairs of words. Play a clip slowly, repeat it aloud, then say your own sentence. The app never uses a microphone or scores speech.
The [pronunciation guide](https://skandisk.org/#pronunciation) explains the draft sounds and IPA symbols.

With listening enabled in Settings, each situation ends with a link to guided sentence dictation. [Hear a café order](https://skandisk.org/practice/#hear/cafe) also plays four turns and asks about the order. Listen before opening the transcript.
One synthetic Norwegian Piper voice reads all [24 clips](../learner-site/practice/audio/manifest.json), one per situation plus three additional café lines. The sounds and rhythm are unverified.
Word dictation plays only the primary dictionary form. It accepts other spellings with the same pronunciation input. One sound can have several meanings.

## How reviews work

**Today** mixes due skills and prioritizes misses. Choose **Practise missed items** to focus on mistakes that are due again.
Reading, listening and writing have separate schedules. Getting a reading choice right cannot clear a missed writing task.
Hints, reveals and practice straight from a word list or entry count as assisted. An unlisted translation may also work. Compare it with the model. Tiles, form drills and self-checks earn no independent credit.

The [scheduler](../learner-site/practice/schedule.mjs) uses [ts-fsrs 5.4.2 with FSRS-6](../learner-site/practice/vendor/SOURCE.txt).
Unaided success scores Good. Misses and assisted answers score Again. Learning steps are 1 and 6 minutes, with a 2-minute relearning step.
Repeating a correct answer early doesn't extend its interval. **Steady in review** requires two unaided successes at least 24 hours apart and a review card that isn't due yet. **Try it with less help** offers another example when eligible.

Defaults are 90% target retention, 20 reviews and 5 new topics per day.
The target is the desired chance of recall when due. Raising it usually means more frequent reviews.
When due work exceeds the remaining review allowance, new topics pause. Set new topics to zero to catch up. Goals reset at local midnight. Overdue items carry forward and you can still open topics yourself.

## Take practice offline and keep a backup

1. Open Practice online and wait for **Ready offline**. Test offline before travelling. The download includes situation audio. Other word clips save as you play them. In Settings you can download all 3,201 word clips (about 14 MB), stop and resume.
2. Use a tab or choose **Install** or **Add to Home Screen** [where supported](https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Guides/Making_PWAs_installable). Offline practice needs service workers and browser storage. Guide and dictionary pages may need a connection.
3. For updates, visit online, let the new files download, close all Practice tabs and installed windows, then reopen. A failed download leaves the previous course available.

Practice stores progress in this browser's IndexedDB without an account, tracking or automatic sync. It fetches site files and audio but never uploads answers or progress.
Clearing site data or losing browser storage can erase your work. If saving fails, export before closing the tab.

- In **Settings**, choose **Export progress**. Keep the JSON private. It contains preferences, review schedules, outcomes and times, including optional checks.
- Use **Choose a backup**, inspect the preview and confirm **Replace practice progress** to replace settings and progress. Invalid files are rejected.
- To undo, select **Export the previous version** and restore that file. Only the most recent pre-restore copy is kept locally.

## What the private checks measure

To opt in, open [Progress](https://skandisk.org/practice/#progress) → **Set up private checks** and indicate prior exposure. You can practise without joining.
For each opening situation, return 7 and 30 days after finishing its starting check.
Each round repeats a word and a recording and adds a fresh reading choice and a constrained writing task. Mark outside help or pass. First responses count. Answers appear at the end. Review dates stay unchanged.

For each skill, compare unaided successes within 24 hours of the due time with all eligible questions. Answered totals include helped responses. Subtract answered, late and skipped from eligible to find missing responses.
The rate divides on-time unaided successes across both delayed rounds by active minutes since opting in, including checks. The timer counts visible question time and pauses after 30 seconds without interaction.
**Repeated practical success** means all four answers correct without help in two rounds for one situation at least a day apart. This can include late rounds. The checks cannot establish fluency or intelligibility.

## Reproduce the course counts

Practice uses the [v2 release at fa73cad](https://github.com/0cwa/universal-skandinavian/tree/fa73cad10a42edad363d879de1a5f43a1bd1acc9/v2/release).
The [feed builder](../scripts/build_practice_evidence.py) verifies the dictionary hash and compact site entries.
The final [Round 12 recheck](https://github.com/0cwa/universal-skandinavian/blob/fa73cad10a42edad363d879de1a5f43a1bd1acc9/v2/release/REVIEW_REPORT.md#independent-audit) found missing equivalents in nine of the same 200 rows reviewed earlier.
The [audit record](https://github.com/0cwa/universal-skandinavian/blob/fa73cad10a42edad363d879de1a5f43a1bd1acc9/v2/data/release_audit.json) also lists 12 borderline observations, one overlapping. Generic translation drills withhold all 20 distinct IDs. A situation can still disambiguate a specific use.
This automated recheck cannot estimate a dictionary-wide error rate or human comprehension.

The [locale tests](../scripts/test_practice_locales.mjs) exercise these **Words** concepts out of 3,201. Each column counts distinct IDs. Alternative forms and 25 retired aliases add no IDs.

| Instructions | Skandisk → meaning | Meaning → Skandisk | Word dictation | Guided inflection |
| --- | ---: | ---: | ---: | ---: |
| English | 1,397 | 1,527 | 3,201 | 2,899 |
| Swedish | 2,569 | 2,719 | 3,201 | 2,899 |
| Danish | 2,271 | 2,321 | 3,201 | 2,899 |
| Bokmål | 2,561 | 2,566 | 3,201 | 2,899 |
| Skandisk | 78 | 78 | 3,201 | 2,899 |

In the four translation courses, reading asks for a meaning of an unambiguous headword. Writing asks for a listed Skandisk headword given a meaning and part of speech. The filters check competing forms, senses and listener risks. English uses editorial glosses. Swedish, Danish and Bokmål use dictionary equivalents with supporting senses.

Immersion uses definition choices and contextual gaps for **78 concepts**. There are 89 concept–headword pairs but 88 distinct spellings because *rekke* fits both a series and a physical row. The course includes 17 extra exercises across 21 situations, four sound pairs and 36 private check tasks across three rounds.
The [word recordings](../learner-site/downloads/v2/skandisk-v2-audio-manifest.json) cover 3,017 distinct primary spellings and 2,999 distinct pronunciation inputs.

From the repository root with Python 3.13 and Node.js 22, run the following checks. FFmpeg enables the silent audio decoding test.

```sh
python scripts/build_practice_evidence.py --verify
python scripts/build_practice_audio.py --verify
python -m unittest discover -s scripts -p 'test_practice*.py'
node --test --test-reporter=spec scripts/test_practice*.mjs scripts/test_readings.mjs
node scripts/practice_cache.mjs --check
```

The Node output separates eligible and exercised IDs from distinct prompts. After changing course files, regenerate the offline list with `node scripts/practice_cache.mjs`.
Follow [Build locally](../README.md#build-locally) to extract the deck audio and open [local Practice](http://localhost:8000/practice/).
For browser checks, follow the [browser workflow](../.github/workflows/translation-browser.yml) to build the successor preview and install Playwright with Chromium, then run `node scripts/browser_practice.cjs` with its `SITE_DIR` and `PLAYWRIGHT_MODULE` settings.

## Learning evidence and product comparisons

[Karpicke and Roediger](https://doi.org/10.1126/science.1152408) found a delayed vocabulary benefit from repeated retrieval. [Kanayama and Kasahara](https://www.jstage.jst.go.jp/article/arele/28/0/28_113/_article/-char/en) found no significant delayed difference among three spacing schedules. Neither study tested Skandisk or established an optimal schedule here.

Like [Anki](https://docs.ankiweb.net/manual/deck-options#fsrs), Skandisk lets you trade off target retention and workload. Like [Duolingo](https://blog.duolingo.com/guide-to-duolingo-practice-hub/), it offers focused listening and mistake review.
[Babbel](https://support.babbel.com/hc/en-us/articles/19211305815570-Speech-recognition) gives microphone-based pronunciation feedback and [Memrise](https://explore.memrise.com/classic-to-early-access) pairs scenarios with native-speaker video. Skandisk uses synthetic audio and private self-comparison. No comparative learning gains have been measured here.

### Proposed independent pilot outside the app

Use an independent evaluator and obtain separate, explicit consent. Keep records locally and share only agreed summaries. No tracking or recordings are required.

1. Before practice, specify success criteria and test prior knowledge. Within each instruction language and experience level, randomly assign learners to adaptive reviews or fixed reviews on days 0, 2 and 5. Match content, feedback, item counts and active time budgets. Log actual minutes and optional reports of outside study.
2. On days 7 and 30, score first attempts before feedback. Separate repeated words from transfer to unseen messages, changed orders and unfamiliar, independently checked voices. Report unaided successes per eligible prompt and per active practice minute by skill and group. Count everyone assigned and report completions, help, skips, late and missing responses separately.
3. Ask a consenting partner unaware of the schedule to act on a fresh spoken order or written plan. Require the right items or meeting details without hints, then repeat with different details at least seven days later. Report calendar days and active minutes to first and repeated success. For anyone still waiting for a second success, report follow-up time and leave the outcome open.
