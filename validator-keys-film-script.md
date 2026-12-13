# VALIDATOR KEYS: THE WINDOW
### A short explainer film — draft script
On behalf of ChimericLabs · 2026-12-13
Research basis: EF blog Dec 6 2026, Vitalik Dec 6 2026, Guillemet Dec 6 2026 (full reads), consensus-specs #5975

---

## OVERVIEW

**Runtime:** ~3 min 30 sec  
**Format:** Animated explainer, dark palette (Fable Nocturne). Voiceover + kinetic text + simple SVG/motion graphics.  
**Tone:** Direct, calm, honest about uncertainty. The first half asks "is this real?" before telling anyone to act.  
**Spine:** (1) Four claims, four voices. (2) What holds vs what is asserted. (3) Which curve is yours. (4) The two keys and the cheap hedge. (5) What to do.

---

## SCENE 1 — FOUR VOICES (0:00–0:45)

*Black screen. A single blinking cursor. Four speaker cards appear in sequence.*

**VO:** Four days. Four voices. Here is what they actually said.

*Card 1 — DRAKE (Dec 3)*  
Label: **Justin Drake · @drakefjustin · EF researcher · 1.4M views**  
Quote appears word by word:  
> "frontier mathematical superintelligence has found an improved classical attack on elliptic curve discrete log"  
> "Do not panic. Do not rush."

**VO:** Drake named three curves: secp256k1, BLS12-381, BN254. He called his numbers "speculative best guesses." The attack runtime has not been published.

*Card 2 — EF (Dec 6)*  
Label: **Ethereum Foundation · @ethereumfndn**  
> "Ethereum L1 is not at risk. ETH and tokens in normal accounts don't depend on BN254, so no action is needed."

**VO:** The EF's official action item was narrow: BN254 — the curve used in ZK proof systems. Not validators. Not wallets.

*Card 3 — VITALIK (Dec 6)*  
Label: **Vitalik Buterin · @VitalikButerin**  
> "No one with direct knowledge is yet willing to come out and say useful things directly, but the whisper networks … are pointing strongly toward elliptic curves having been significantly weakened"

**VO:** BLS12-381 — the validator signing curve — goes from "comfortably safe," in his words, to "maybe within nation-state reach."

*Card 4 — GUILLEMET (Dec 6)*  
Label: **Charles Guillemet · @P3b7_ · Ledger CTO**  
> "Don't panic, don't trust, verify."

**VO:** Guillemet's counter: the 78-bit estimate comes from CurveSmash — 169 estimates submitted, zero accepted — and ignores memory cost. Warning users is legitimate. The specific numbers are not settled.

---

## SCENE 2 — WHAT HOLDS (0:45–1:15)

*Three-column grid appears. Each row: CLAIM / TYPE / EVIDENCE.*

**VO:** Not all four voices carry the same weight. Here is how they grade out.

*Row 1:*  
CLAIM: BN254 insecure to classical attackers  
TYPE: **Published advisory**  
EVIDENCE: EF-signed blog (Drake + Sanso, Dec 6)

*Row 2:*  
CLAIM: secp256k1 and BLS12-381 weakened  
TYPE: **Estimate — unpublished**  
EVIDENCE: Drake Dec 3; runtime not public; "speculative best guesses"

*Row 3:*  
CLAIM: Elliptic curves broadly weakened  
TYPE: **Indirect signal**  
EVIDENCE: Vitalik "whisper networks" — explicitly not a first-hand claim

*Row 4:*  
CLAIM: 78-bit estimates are contested  
TYPE: **Counter-evidence**  
EVIDENCE: 169 CurveSmash estimates, 0 accepted; memory bound ignored

*Text holds:*  
> Three things would settle this:  
> 1. A solved ZKNox 160-bit ECDLP challenge (none so far)  
> 2. CurveSmash accepted submission (zero so far)  
> 3. Drake's attack runtime, published

**VO:** As of December 2026: no public break of BLS12-381 is known. On December 5, OpenAI and Anthropic jointly reported undisclosed weaknesses in some classical cryptography, naming no specific curve. BLS12-381 is neither confirmed nor cleared — exposure is unknown. The EF's one firm action item covers BN254 and ZK proof tools. Drake's claim about BLS12-381 is a credible but unconfirmed estimate — his own words: "speculative best guesses."

---

## SCENE 3 — WHICH CURVE IS YOURS (1:15–1:40)

*Three large boxes side by side, each with an icon: privacy pool, validator beacon, wallet.*

**BN254**  
*Red label: ACT NOW if you use BN254-based privacy tools.*  
**VO:** BN254 is in Tornado Cash and some L2 proof systems. If you use them: EF says act. If you are a validator or plain ETH holder — this is not your curve.

**BLS12-381**  
*Amber label: CONCERN — no confirmed break.*  
**VO:** This is the validator signing curve. Vitalik says it may no longer be comfortably safe. The PQ roadmap replaces it entirely. The credential steps below set you up for that transition — regardless of how the threat resolves.

**secp256k1**  
*Amber label: NAMED — no confirmed break.*  
**VO:** This is ETH wallets and withdrawal addresses. Drake named it. No published claim it has been broken. The main exposure point: a transaction from your withdrawal address permanently reveals this key.

---

## SCENE 4 — TWO KEYS (1:40–2:10)

*Split screen. Left: a waveform (signing). Right: a locked vault door (withdrawal).*

**VO:** Every Ethereum validator has two completely separate key systems.

*Left panel:*  
Label: **SIGNING KEY · BLS12-381**  
Subtext: "Public by design. Attests once per epoch."

*Right panel:*  
Label: **WITHDRAWAL CREDENTIAL**  
Subtext: "32 bytes. Says where your ETH goes. Has a type: 0x00, 0x01, or 0x02."

**VO:** The signing key is public — it has to be. The withdrawal credential is different. It is an address in the beacon state, and the type prefix controls your exposure.

*The right panel zooms in. Three boxes appear: red 0x00, amber 0x01, green 0x02.*

*0x00 — red: "No automatic withdrawals. Funds locked at PQ fork."*  
*0x01 — amber: "Execution address. Partial rewards sweep."*  
*0x02 — green: "Compounding. Up to 2,048 ETH. PQ-ready."*

**VO:** 0x00 is the one to clear first. Free. No exit. No downtime. The only class with a "funds locked" outcome at the PQ fork.

---

## SCENE 5 — THE CHEAP HEDGE (2:10–2:40)

*Clean checklist. Items appear one by one.*

**VO:** Here is what the moves actually cost.

**0x00 → 0x01**  
*Green check: "Free. No exit. No downtime."*  
**VO:** BLSToExecutionChange — signed with the BLS withdrawal key from your mnemonic. Free. Your validator keeps attesting. This is the cheap hedge: it costs nothing, and it eliminates the worst-case outcome regardless of how the threat resolves.

**0x01 → 0x02**  
*Amber arrow: "Costs gas. Irreversible."*  
**VO:** A self-consolidation transaction from your withdrawal address. Costs a small gas fee. For a same-validator switch — no pause, no queue. For a merge of multiple validators, the source exits and waits about 27 hours in the churn queue.

*Note on screen:*  
> Queue math: 2 consolidation requests per block network-wide max.  
> 687k validators on 0x01 = 48–95 days to clear the queue.  
> Early movers pay 606 wei today.

*Note:*  
> The first transaction from your withdrawal address permanently reveals its secp256k1 pubkey. Consider a contract wallet (e.g., Safe) for large stakes.

---

## SCENE 6 — WHO SAID WHAT (2:40–3:05)

*Credits cards.*

**Justin Drake @drakefjustin** — EF researcher  
"Do not panic. Do not rush." — 8–12 weeks for custodians (his advocacy, not EF policy)

**Preston Van Loon @preston_vanloon** — Prysm lead  
"I think the incentives weren't there… Now the incentive is PQ threat." (verbatim excerpt, X Dec 12 2026) Consolidation adoption was low for a real reason: source validators stop attesting during the merge (brief outage, no rewards). PQ threat resets that trade-off.

**@jchaskin22** — Ethereum researcher  
"PQ sigs 23× larger AND aggregation is lost"

**@donnoh_eth**  
"0x02 credentials surpassed 0x01 — 28k validators vs 687k"

**Charles Guillemet @P3b7_** — Ledger CTO  
"Don't panic, don't trust, verify."

---

## SCENE 7 — WHAT TO DO (3:05–3:35)

*Final screen. Three clean lines.*

**VO:** The bottom line.

1. **If 0x00: upgrade to 0x01 now.** Free. No downtime. The only class with a "funds locked" outcome.

2. **Plan 0x01 → 0x02 in January.** Wait for the Dec 17/22 core-dev calls, then act. EF targets Hegotá Q1 2027. Queue math: 48–95 days at the network cap — early movers pay less.

3. **Check first.** beaconcha.in or one curl command. No keys, no signing, no transactions.

*Final line holds:*  
> "Do not panic. Do not rush."  
> — Justin Drake, @drakefjustin, December 3, 2026

*Fade to black. ChimericLabs wordmark.*

---

## NOTES FOR PRODUCTION

- Verdict in scene 2: "No public break of BLS12-381 is known as of December 2026. OpenAI/Anthropic reported undisclosed classical weaknesses Dec 5 without naming curves; BLS12-381 exposure unknown."
- Scene 1 four-voice sequence: each card holds for ~8 seconds; total ~30 sec paced
- Scene 2 grid: animate rows in sequence, final three "settling tests" held until VO finishes
- Drake caveats ("speculative best guesses", "do not panic") must appear on screen, not just in VO
- EF Dec 6 post is BN254-only: scene 1 and scene 3 both say so plainly
- Queue math in scene 5: "2 requests/block, 687k validators, 48–95 days" — from confirmed EIP-7251 and chain data, Dec 13
- Spec #5975 (Dec 8): 0x01 may be sufficient for PQ registration — firm rule is "not 0x00"; final Hegotá scope at ACDC Dec 17 and Dec 22
- EF targets Hegotá Q1 2027; Glamsterdam Jan 26, 2027
- Preston Van Loon framing (scene 6): consolidation adoption was low due to real costs (brief outage, no rewards during merge); PQ threat is the new incentive. Source: @preston_vanloon X Dec 12 2026.
- Break-even math (consolidation vs PQ overhead): at 23× PQ sig size (jchaskin22), 23-to-1 consolidation roughly cancels the per-ETH penalty; 64-to-1 max (EIP-7251: 2,048÷32) leaves PQ 2.8× lighter per ETH than today's BLS. (Arithmetic: 64/23≈2.8; break-even k≈23.)

