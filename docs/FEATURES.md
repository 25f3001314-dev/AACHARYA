# The doctors' 15 features: status

Honest key: **Built + tested** = runs in the brain and is checked by automated tests. **Written, compiles** = in the
keychain firmware; it builds, but has not been run on the real board together with the bridge. **Not built** = not
there.

| # | Feature | Status | Where | Checked by |
|---|---|---|---|---|
| 1 | Wake word "Hey Aacharya" | **Not built.** The keychain uses touch-to-talk. A wake word needs a small always-on keyword model on the chip. The brain already accepts the call name in front of a question ("Hey Aacharya, ...") so a typed or spoken-and-transcribed call works. | `Aacharya.ino` (comment), `brain/nlu.py` | `test_f01...`, `test_the_wake_word_is_honestly_marked_as_not_built` |
| 2 | Show "Aacharya" when powered on | Written, compiles | `Aacharya.ino` splash screen | `test_the_name_and_the_eyes_are_there` (source check only) |
| 3 | Database: name, age, prakriti test | Built + tested | `brain/store.py`, `brain/agents/profile.py` | `test_f03...`, `test_conversation.py` |
| 4 | Tell the prakriti | Built + tested. A 59-question test (from the doctors' 62-item sheet), pause and resume, result with dosha scores. | `brain/prakriti.py`, `profile.py` | `test_f04...`, `test_prakriti.py` |
| 5 | Prakriti-customised answers | Built + tested. The person's prakriti nudges retrieval and is part of the model's one-line profile. | `retrieval.py`, `brain/prompt.py` | `test_f05...` |
| 6 | Answers by place, time of day, season, prakriti | Built + tested. Season from the calendar (Ritu), time of day (Kaal), place type (Desha) from the stated city. "This season" questions are expanded with the current season. | `brain/content.py`, `knowledge.py` | `test_f06...` |
| 7 | Symptoms → cross-questions → suspected cause | Built + tested. 13 flows. Warning-sign questions first; result is a "possible cause" with a note that it is a guess, never a diagnosis. | `brain/agents/symptom.py`, `symptom_flows.json` | `test_f07...`, `test_flows.py` (47 tests) |
| 8 | Home remedies | Built + tested. Each flow's result has household measures; remedies are also retrievable. | flows, corpus (47 remedy passages) | `test_f08...` |
| 9 | Yoga | Built + tested. 13 practices with who should not do them; also offered with a complaint. | `brain/agents/yoga.py`, `yoga.json` | `test_f09...` |
| 10 | Warning signs → hospital | Built + tested. Hindi, English, romanised Hindi, Tamil and Telugu (own script). 112 for emergencies, 14416 for distress. | `brain/safety.py` | `test_f10...`, `test_safety.py` (87 tests), `test_language.py` |
| 11 | Wi-Fi | Written, compiles. Credentials are set once from the Chrome installer page; the keychain reconnects by itself. | `Aacharya.ino`, `dist/Aacharya_Installer.html` | `test_the_installer_can_read_what_the_firmware_prints_for_PING` |
| 12 | Long-press On/Off | Written, compiles. Hold about 2 s to sleep (deep sleep); hold again to wake (wake pin GPIO13, touch pad active HIGH); a short bump does not wake it; it also sleeps after 10 minutes unused. | `Aacharya.ino` (`goToSleep`, `armTouchWake`) | `test_the_touch_pad_is_the_wake_up_pin...`, `test_power_off_waits_for_the_finger_to_lift...` |
| 13 | Eye animation | Written, compiles. Eyes blink, look around, wander while thinking, squint happily while speaking. Drawn by one task so that the screen never tears. | `Aacharya.ino` (`drawEye`, `uiTask`) | `test_only_the_ui_task_draws_after_start_up` |
| 14 | Sweet voice in English, Hindi, Tamil, Telugu | Built. The reply names the language to speak (`X-Aacharya-Lang`) and the bridge returns Sarvam `bulbul:v3` speech in it, at a slightly slow pace. The speaker and pace are settings (`SARVAM_TTS_SPEAKER`, default `priya`; `SARVAM_TTS_PACE`, default 0.9). Which voice sounds sweetest is a matter of listening and can be changed without code. | `brain/sarvam.py`, `bridge/server.py` | `test_f14...`, `test_bridge.py` |
| 15 | Answer in the language of the question | Built + tested. Hindi, English, Tamil, Telugu; follow-up "yes"/"no" keep the flow's language. | `brain/agents/language.py` | `test_f15...`, `test_language.py` |

## What is still open

* Features **2, 11, 12, 13** run on the real board only once it is flashed with the installer and tried with the bridge.
  The firmware compiles and its contract with the bridge is tested from the source, which is not the same as watching it
  work.
* Feature **1** needs a decision: an always-on keyword model on the ESP32-S3 (for example a small "Hey Aacharya" model),
  or keeping touch-to-talk, which also saves battery.
* Battery: the enclosure plan mixes an 18650 cell and a 1000 mAh LiPo; one has to be chosen before the case is closed.
