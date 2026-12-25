# AUDIO_QA_1226 — audio QA of every published film

Scope: 42 unique films — 27 from research/filmkit/films.json, 18 from research/abc/index.html, 3 shared; all research/**/*.mp4 with an audio stream (every one had aac audio). One ffmpeg at a time under `nice -n 19`.

Checks: ebur128=peak=true (integrated loudness I, true peak TP), full-scale clipped sample count (s16le decode), silencedetect noise=-45dB (gaps >2 s), audio-stream vs video-stream duration (fail >0.3 s), RMS of last 100 ms (abrupt end).

## Failures

| film | finding |
|---|---|
| research/filmkit/shrek-mug.mp4 | 167 full-scale clipped samples; true peak **+1.9 dBTP**; **abrupt end** — last 100 ms RMS −18.3 dBFS, flat across the final second, no fade-out, cut at full level; integrated −15.4 LUFS hottest of the −16 group |
| research/filmkit/twelve-countries.mp4 | 1 full-scale clipped sample; true peak **+1.1 dBTP**; integrated −14.9 LUFS; final 200 ms silent after loud playback |
| research/filmkit/abc-claim.mp4 | true peak **+0.8 dBTP** intersample overshoot (no full-scale samples) |
| research/filmkit/whale-above-the-clouds.mp4 | 1 full-scale clipped sample; true peak **+0.5 dBTP** |
| research/filmkit/skull-crack.mp4 | **silent gap 31.50–34.01 s = 2.50 s** (>2 s, trailing to end); true peak 0.0 dBFS at full scale |
| research/filmkit/spirit-train.mp4 | **silent gap 44.95–48.02 s = 3.07 s** (>2 s, trailing to end) |

Re-checked on main at landing (PR #657 `1c4d32ca` tamed the peaks after this audit ran): shrek-mug true peak −1.9 dBFS, 0 full-scale clipped samples, last-100 ms RMS −34.1 dBFS; twelve-countries, abc-claim, whale-above-the-clouds, skull-crack true peaks ≤ −1.5 dBFS. Standing findings: skull-crack silence 31.51–34.01 s and spirit-train 44.95–48.02 s trailing gaps.

## Worst 5 (true-peak overshoot and clipping)

shrek-mug (+1.9 dBTP, 167 clipped) > twelve-countries (+1.1, 1) > abc-claim (+0.8) > whale-above-the-clouds (+0.5, 1) > skull-crack (0.0 dBFS full scale + 2.50 s trailing silence).

## Passed everywhere

- Audio vs video duration mismatch >0.3 s: **none** (largest 0.082 s, lantern-thief; all others ≤0.03 s).
- Silent gaps >2 s elsewhere: none besides the two trailing gaps above.
- Ends elsewhere fade out or end silent (last 100 ms RMS ≤ −44 dBFS except shrek-mug).
