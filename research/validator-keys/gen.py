#!/usr/bin/env python3
"""Generate illustrated article for val-eth-explainer film."""
import pathlib

FRAMES = pathlib.Path(__file__).parent / "frames"
OUT = pathlib.Path(__file__).parent / "val-eth-article.html"

def img(name, alt):
    return f'<img src="frames/{name}.jpg" alt="{alt}" class="scene-img" loading="lazy">'

SCENES = [
    {
        "id": "s01",
        "title": "Your Validator Keys",
        "sub": "Two separate key systems — not one. The withdrawal credential is the one you can upgrade.",
        "img_alt": "Title card: 'YOUR VALIDATOR KEYS' with three coloured tags — 0x00 in coral, 0x01 in blue, 0x02 in green, and tagline 'What they really are — and what to do'",
        "body": """
<p>Every Ethereum validator runs two distinct key systems.</p>
<p>The <strong>signing key</strong> (BLS12-381 curve) is public by design. It attests once per epoch and is known to the whole network. You cannot hide it and you do not need to.</p>
<p>The <strong>withdrawal credential</strong> controls where your ETH goes when you exit or receive rewards. Under 0x00 it is derived from a BLS withdrawal key (which is itself derived from your mnemonic, using EIP-2334 derivation). Under 0x01 and 0x02 it is an execution-layer address — usually an EOA (externally owned account with a secp256k1 key), though it can also be a contract. The one-byte prefix 0x00, 0x01, or 0x02 is a type tag, not a curve name.</p>
<p class="def"><strong>Withdrawal prefix:</strong> a single byte at the start of your withdrawal credential. It is not a key or a curve — it is a type tag that determines how your validator receives funds and which PQ upgrade path is available.</p>
        """
    },
    {
        "id": "s02",
        "title": "An elliptic curve: easy forward, hard to reverse",
        "sub": "The math behind private keys — and why the security estimate, not the problem itself, is what shifts",
        "img_alt": "Elliptic curve with points P, Q, R' (third intersection of secant line through P and Q), and P+Q (reflection of R' across the x-axis) marked; callout box on the right: 'Easy forward: k·G = Public Key' (yellow) and 'Hard to reverse: k from Public Key = ?' (red), with 'Classical computers: no.'",
        "body": """
<p>An elliptic curve is a mathematical structure where multiplying a point by a number is easy to compute but hard to reverse.</p>
<p>Your private key is a large number. Your public key is that number multiplied onto the curve. Anyone can verify a signature using the public key; recovering the private key from the public key requires solving the <strong>elliptic curve discrete logarithm problem</strong>. The best known classical algorithm, Pollard's rho, takes roughly √n steps where n is the group order — for a 256-bit group, that is about √(2^256) = 2^128 steps. For secp256k1 (256-bit group) this gives ~128 bits of classical security. BLS12-381 and BN254 also have ~255-bit subgroups, so the rho measure also gives ~127 bits — comparable to secp256k1. Their practical security estimates are lower not from rho itself but from pairing-specific and embedding-field attacks that reduce the effective security margin.</p>
<p>Ethereum uses three different curves for three different purposes. Each has different security properties and a different threat level as of December 2026.</p>
<p><strong>Quantum threat (Shor's algorithm):</strong> A cryptographically relevant quantum computer (CRQC) running Shor's algorithm could solve the elliptic-curve discrete log in polynomial time — breaking BLS12-381 (validator signing), secp256k1 (the keys underlying 0x01 and 0x02 withdrawal addresses — usually EOAs), and BN254 (ZK proofs, used in some L2s and protocols). Note: a 0x01 or 0x02 withdrawal credential stores an execution-layer address directly (the standard Ethereum address is the keccak hash of a secp256k1 public key). An account that has never signed a transaction has not yet exposed its public key on-chain, so Shor cannot attack the underlying key yet. Once the account signs any transaction, the public key is on-chain. Under 0x00, the credential hashes a BLS withdrawal key; that key is revealed at BLSToExecutionChange. The hash delays exposure; it does not eliminate the threat. The keccak hash of a secp256k1 public key is not broken by Shor — Shor attacks elliptic-curve discrete log, not hash preimages. Symmetric keys rely on different math; Grover's algorithm gives only a quadratic speedup, not a full break. Multiple outlets (Coinotag, Forklog, Unchained, <a href="https://blockonomi.com/ethereum-researcher-justin-drake-declares-cryptographic-war-mode-on-bitcoins-secp256k1-curve/" target="_blank" rel="noopener noreferrer">Blockonomi</a>, Bankless) reported Drake's Dec 3 claim as an AI-found improvement in classical elliptic-curve algorithms — not a CRQC; no such computer exists yet.</p>
<p class="def"><strong>Elliptic curve discrete log:</strong> given a public key Q = k·G, find k. Computing Q from k is fast; reversing it takes roughly √n steps (classical) or polynomial time (quantum Shor). This asymmetry underlies all three elliptic-curve systems in Ethereum (BN254 for ZK proofs, BLS12-381 for validator signing, secp256k1 for EOA account keys).</p>
        """
    },
    {
        "id": "s03",
        "title": "Three curves. Three jobs.",
        "sub": "BN254 is for ZK proofs. BLS12-381 is for validators. secp256k1 is for EOA account keys.",
        "img_alt": "Three cards: BN254 (red, ZK PROOFS), BLS12-381 (blue, VALIDATORS), secp256k1 (green, EOA KEYS), each with tagline bullets and a status pill",
        "body": """
<p>The Ethereum ecosystem uses three elliptic curves, each for a distinct job:</p>
<ul>
<li><strong>BN254</strong> (<span class="tag red">ZK PROOFS</span>): Used in Tornado Cash and some L2 proof systems. The EF Dec 6 post-quantum roadmap update explicitly called BN254 insecure. This is <em>not</em> your validator signing curve and not your wallet key.</li>
<li><strong>BLS12-381</strong> (<span class="tag amber">VALIDATORS</span>): The validator signing curve. Vitalik Buterin wrote on Dec 6 that it is "maybe within nation-state reach, in any case no longer comfortably safe." No public break is known as of December 2026.</li>
<li><strong>secp256k1</strong> (<span class="tag green">EOA KEYS</span>): EOA account keys (the keys behind many 0x01/0x02 withdrawal addresses, and also standard Ethereum addresses). The EF Dec 6 roadmap update: "no action needed for accounts." Drake is reported by multiple outlets to have named this curve in his Dec 3 claim; no published break exists.</li>
</ul>
<p>Source: <a href="https://ethereum.org/en/roadmap/pq-security/" target="_blank" rel="noopener noreferrer">EF post-quantum roadmap</a> (updated Dec 6) · @VitalikButerin Dec 6 · Justin Drake Dec 3 (reported by Coinotag, Forklog, Unchained, Bankless)</p>
        """
    },
    {
        "id": "s04",
        "title": "0x00, 0x01, and 0x02 are withdrawal prefixes",
        "sub": "Not keys, not curves — type tags that control how rewards are paid out",
        "img_alt": "Three cards side-by-side: 0x00 (coral, BLS key hash, 'Legacy, pre-Capella 2023', 'No ETH address set yet', MIGRATE), 0x01 (blue, ETH withdrawal address, rewards auto-swept, STANDARD), 0x02 (green, Compounding Pectra, rewards compound, NEW)",
        "body": """
<p>The hex prefixes 0x00, 0x01, and 0x02 are not cryptographic keys and have nothing to do with which elliptic curve your signing key uses. They are type tags on your withdrawal credential.</p>
<ul>
<li><strong>0x00:</strong> The original format. No automatic reward sweeps — no withdrawals at all until migrated. Under draft EIP-8483 (Hegotá fork, no date yet), 0x00 validators would be unable to register a PQ key. The specific consequence is defined in a draft EIP and subject to change before any fork.</li>
<li><strong>0x01:</strong> Points to an execution (EVM) address. Partial rewards sweep automatically, cycling through all validators in the registry (about every 6 days at ~715k validators, 16 withdrawals per block). 0x01 credentials could be set at deposit before Capella; withdrawals and partial-reward sweeps became active with Capella (April 2023). Compatible with PQ key registration per draft EIP-8483 (confirmed by consensus-specs #5975).</li>
<li><strong>0x02:</strong> Compounding credentials introduced in EIP-7251. Can hold up to 2,048 ETH per validator. Also compatible with PQ key registration.</li>
</ul>
<p class="def"><strong>EIP (Ethereum Improvement Proposal):</strong> a formal specification for a change to Ethereum. "Draft" means it is proposed but not yet scheduled for a fork.</p>
        """
    },
    {
        "id": "s05",
        "title": "0x00 → 0x01: one message, no exit required",
        "sub": "Free, no validator downtime, eliminates the worst-case outcome from draft EIP-8483",
        "img_alt": "Flow diagram: 0x00 card → BLSToExecutionChange message box (signed by withdrawal key) → 0x01 card; 'Validator stays active throughout — no exit, no queue' in green, 'NO EXIT' pill, 'One-way. Cannot be undone.'",
        "body": """
<p>If your withdrawal credential starts with 0x00, you can upgrade it to 0x01 for free with a single signed message called a <strong>BLSToExecutionChange</strong>.</p>
<p>Your validator keeps attesting the whole time — no exit, no queue wait, no downtime, no lost rewards. You sign with the BLS withdrawal key derived from your original mnemonic (not your signing key).</p>
<p>Under draft EIP-8483 as currently written, 0x00 validators at the Hegotá fork would be unable to register a PQ key. Moving to 0x01 costs nothing and removes that exposure under the EIP as currently drafted.</p>
<p><strong>When to do it:</strong> Do it now — it is free and there is no downside to acting; nothing else is urgent.</p>
        """
    },
    {
        "id": "s06",
        "title": "0x01 → 0x02: compounding rewards, with an optional PQ route",
        "sub": "EIP-8483 (draft) accepts both 0x01 and 0x02; 0x02 also unlocks compounding",
        "img_alt": "Flow: 0x01 card → consolidation request box (EIP-7251, multi-val: source exits) → 0x02 card; small grey note below box: self-consolidation processed in-block, no exit, no pending_consolidations queue; both paths subject to 2/block EL contract cap; orange banner: EIP-8483 accepts 0x01 or 0x02 for PQ key registration",
        "body": """
<p>Moving from 0x01 to 0x02 is a <strong>self-consolidation</strong> transaction from your withdrawal address. It is irreversible.</p>
<p>Benefits: rewards compound (stake grows above 32 ETH, up to 2,048 ETH). It is also one route to PQ key registration under draft EIP-8483 — but so is staying on 0x01. Consensus-specs #5975 (Dec 8) confirmed that 0x01 is accepted; the current rule as drafted is <em>not 0x00</em>. Moving to 0x02 is therefore about compounding, not a PQ requirement.</p>
<p><strong>Queue math:</strong> <a href="https://eips.ethereum.org/EIPS/eip-7251" target="_blank" rel="noopener noreferrer">EIP-7251</a> consolidation requests pass through the execution-layer system contract (MAX_CONSOLIDATION_REQUESTS_PER_BLOCK=2, TARGET=1 — fee rises exponentially above the target). At ~687,000 validators on 0x01 and ~7,200 blocks per day, the EL cap alone implies ≈ 48 days if everyone switched simultaneously — a theoretical floor only: sustained throughput above the target is fee-priced out within hours, so the realistic all-at-once timeline is closer to ~95 days. For self-consolidation (source == target, 0x01 → 0x02), the request is processed in the same block — it skips the <code>pending_consolidations</code> queue and the validator keeps attesting. For multi-validator merges (source ≠ target), the source validator exits and enters the pending_consolidations queue, adding further delay.</p>
<p>On adoption context: before the PQ discussion, actual consolidation was low partly because the source validator stops attesting during a multi-validator merge — a real cost when compounding was the only benefit. The PQ context changes that trade-off for many stakers (Preston Van Loon, Prysm lead, @preston_vanloon, Dec 12).</p>
        """
    },
    {
        "id": "s07",
        "title": "What news outlets reported Drake said on Dec 3",
        "sub": "Coinotag, Forklog, Unchained and Bankless reported Drake's Dec 3 claim; Vitalik and EF posted Dec 6",
        "img_alt": "Three-row curve table: BN254 (coral, EF Dec 6: insecure), BLS12-381 (yellow, Vitalik: nation-state reach), secp256k1 (green, EF: no action needed); violet box: Drake 'Do not panic. Do not rush.' — figures speculative, rotation for custodians; cobalt VERDICT box: no public break of BLS12-381 known Dec 2026; Drake secp256k1 ~85 bits vs Guillemet BLS12-381 ~78 bits — different curves",
        "body": """
<p>Coinotag, Forklog, Unchained and Bankless reported that on December 3, Justin Drake (EF researcher, @drakefjustin) posted a claim about an AI-found improvement in classical algorithms against elliptic-curve cryptography — details not published. These outlets report Drake named three curves — secp256k1, BLS12-381, and BN254 — and that his security estimate for secp256k1 shifted from ~128 bits to ~85 bits (described as "speculative best guesses" per the outlets). Drake said "Do not panic. Do not rush." He reportedly advocated rotation "within weeks, e.g. 8–12 weeks" for custodians holding assets on behalf of others — his personal view, not EF policy.</p>
<p>Vitalik Buterin (Dec 6, primary): BLS12-381 goes from "comfortably safe" to "maybe within nation-state reach, in any case no longer comfortably safe." He cited "whisper networks pointing strongly toward elliptic curves having been significantly weakened" — explicitly not a first-hand claim.</p>
<p>Charles Guillemet (Ledger CTO, @P3b7_, Dec 6) ran CurveSmash against 169 public entries; none passed the tool's bounds. This says nothing direct about Drake's unpublished claim.</p>
<p>Separately, Guillemet published a security estimate of ~78 bits for BLS12-381 (the validator signing curve), assuming 2^108 RAM is free — an attacker-favourable bound. The outlets report Drake's figure as ~85 bits for secp256k1 (the EOA wallet curve) — a different curve. These two figures, one from Guillemet and one attributed to Drake via outlets, are for different curves and are not directly comparable. "Don't panic, don't trust, verify."</p>
<p><strong>As of Dec 2026:</strong> No public break of BLS12-381 is known. This is a claimed improvement in classical algorithms — not a CRQC.</p>
        """
    },
    {
        "id": "s08",
        "title": "PQ signatures need far fewer validators",
        "sub": "23× larger signatures (per @jchaskin22) mean the current validator count makes PQ aggregation impractical",
        "img_alt": "Two panels: 'TODAY: BLS' showing ~715k validators → 96 bytes per committee (feasible); 'WITH PQ: leanXMSS' showing ~22k per-slot attestations × ~2.2 KB each (derived: 23 × 96 B) ≈ 49 MB per slot — far beyond block limits; green banner: Fix: consolidation — 64 validators at 32 ETH → 1 at 2048 ETH",
        "body": """
<p>Post-quantum (PQ) signatures using leanXMSS are roughly 23× larger than current BLS12-381 signatures (per researcher @jchaskin22; aggregation is also lost).</p>
<p>With ~715k active validators on 0x01/0x02 (687k and 28k respectively, per @donnoh_eth Dec 12 tweet), each slot's ~22k attestations carrying a ~2.2 KB PQ signature would total roughly 49 MB per slot — far beyond current Ethereum block limits.</p>
<p>The PQ roadmap therefore requires dramatically reducing the validator count first. <a href="https://eips.ethereum.org/EIPS/eip-7251" target="_blank" rel="noopener noreferrer">EIP-7251</a> (the consolidation EIP) lets validators hold up to 2,048 ETH each, allowing the same total stake with far fewer validators. Draft PQ-Orbit targets 6,144 finality validators — 6,144 × 2,048 ETH ≈ 12.6M ETH, below the current total stake, confirming PQ-Orbit needs a committee or subset, not full consolidation.</p>
<p>Consolidation savings: consolidating 64 validators (each at 32 ETH → 1 at 2,048 ETH) replaces 64 BLS signatures with 1 leanXMSS signature. Since leanXMSS is 23× larger than a single BLS signature, the total bytes drop from 64 BLS-units to 23 BLS-units: a 2.8× reduction (64 ÷ 23 ≈ 2.8) compared to 64 un-merged BLS validators (today's baseline). Break-even — where merging neutralises the PQ overhead — is consolidating 23 validators into 1. Today's BLS goes further still — signatures across a committee slot aggregate to a single 96-byte value per committee.</p>
        """
    },
    {
        "id": "s09",
        "title": "ETH PQ plan: leanXMSS + EIP-8530",
        "sub": "Two planned upgrades — Hegotá (EIP-8365, EIP-8483, proposed Dec 2026), Izar after. No confirmed mainnet dates.",
        "img_alt": "Three cards: leanXMSS (purple, hash-based, quantum-safe, ~23× larger than BLS), EIP-8530 draft (yellow, BLS to leanXMSS, Izar fork, no fork date), PQ-Orbit (blue, 6,144 finality validators, STARK aggregation, under development)",
        "body": """
<p>The Ethereum Foundation's post-quantum roadmap targets two upgrades:</p>
<ul>
<li><strong>Hegotá fork:</strong> Proposed in December 2026 Ethereum core-dev discussions; no mainnet date set. Includes <a href="https://eips.ethereum.org/EIPS/eip-8365" target="_blank" rel="noopener noreferrer">draft EIP-8365</a> (blocks new 0x00 deposits) and <a href="https://eips.ethereum.org/EIPS/eip-8483" target="_blank" rel="noopener noreferrer">draft EIP-8483</a> (adds PQ key registration for 0x01/0x02 validators). EF post-quantum roadmap: <a href="https://pq.ethereum.org" target="_blank" rel="noopener noreferrer">pq.ethereum.org</a>.</li>
<li><strong>Izar fork</strong> (after Hegotá): Includes <a href="https://eips.ethereum.org/EIPS/eip-8530" target="_blank" rel="noopener noreferrer">draft EIP-8530</a> — replaces BLS12-381 signing keys with leanXMSS + STARKs. No fork date.</li>
</ul>
<p>Draft proposal PQ-Orbit proposes a network of 6,144 finality validators as the PQ target — 6,144 × 2,048 ETH ≈ 12.6M ETH, below total staked, so PQ-Orbit targets a committee or subset, not the full validator set. PQ-Orbit uses STARK proofs to replace BLS signature aggregation. This is a draft; exact numbers will evolve.</p>
<p class="def"><strong>leanXMSS:</strong> a post-quantum signature scheme based on hash functions rather than elliptic curves. Secure against quantum computers, but roughly 23× larger per validator signature than current BLS (per @jchaskin22; individual size increases and native aggregation is lost).</p>
        """
    },
    {
        "id": "s10",
        "title": "Not 0x00: the PQ rule as currently drafted",
        "sub": "Both 0x01 and 0x02 work for PQ key registration under draft EIP-8483",
        "img_alt": "Two panels: 0x00 (coral, cannot register PQ key under draft EIP-8483) vs 0x01/0x02 (green, eligible under draft EIP-8483, confirmed by specs #5975)",
        "body": """
<p>Draft EIP-8483 defines which validators can register a post-quantum key before the Izar fork. The rule is simple: not 0x00.</p>
<p>Both 0x01 and 0x02 are compatible with PQ key registration. This was confirmed by <a href="https://github.com/ethereum/consensus-specs/pull/5975" target="_blank" rel="noopener noreferrer">consensus-specs PR #5975</a> (merged Dec 8, 2026), which added 0x01 as an accepted credential type alongside 0x02.</p>
<p>Under draft EIP-8483 as currently written, validators on 0x00 at the Hegotá fork would be unable to register a PQ key. 0x00 → 0x01 is free, and there is no reason to wait.</p>
<p>If you are on 0x00, migrating to 0x01 is the action item — it is free, requires no downtime, and removes exposure under the draft as currently written. The count of validators still on 0x00 is not easily visible in one place; check yours on beaconcha.in (validator → Deposits tab). 0x01 → 0x02 is a separate, optional move that unlocks compounding and is one of two valid PQ routes. When the EIP-8483 contract goes live on Hegotá, eligible validators will register their PQ key at that point — Hegotá has no fork date as of December 2026.</p>
        """
    },
    {
        "id": "s11",
        "title": "EF: L1 not at risk. No fork date. Check, migrate, done.",
        "sub": "Three steps in order, at a measured pace",
        "img_alt": "Three-step checklist: 1) Check prefix on beaconcha.in validator Deposits tab — no keys, no signing; 2) If 0x00, BLSToExecutionChange — free, no exit, use Ethereum Staking Launchpad; EIP-8483 (Hegotá): enables PQ key registration for 0x01/0x02; 3) If 0x01 → 0x02 optional — no rush, 0x01 also qualifies for PQ key registration, no fork date; orange banner: Do not panic. Do not rush. 0x00→0x01 now (free); nothing else is urgent.",
        "body": """
<p>The EF's headline from Dec 6: "Ethereum L1 is not at risk." ETH and tokens in normal accounts are not affected by BN254. The PQ upgrade has not been scheduled for mainnet. Drake (per secondary reporting) said "Do not panic. Do not rush."</p>
<p>The sequence that handles everything:</p>
<ol>
<li><strong>Check your credentials.</strong> beaconcha.in → validator → Deposits tab shows your withdrawal credential type for every validator. No keys, no signing, no transactions required just to check.</li>
<li><strong>If 0x00: migrate to 0x01 soon.</strong> Free. No downtime. Removes exposure to draft EIP-8483's exclusion as currently written. Use the Ethereum Staking Launchpad (launchpad.ethereum.org) or an air-gapped offline tool to generate and submit the BLSToExecutionChange message — this step requires your mnemonic or BLS withdrawal key. Use only the official site.</li>
<li><strong>If 0x01 → plan 0x02 (optional).</strong> This is optional for PQ eligibility (0x01 also qualifies) but enables compounding and consolidation. A same-validator credential switch (self-consolidation) is processed in-block — no exit, no pending_consolidations queue, no attestation pause. The EL contract cap (TARGET 1, MAX 2 per block, exponential fee above target) applies at scale; see the 0x02 section for details.</li>
</ol>
<p>Nobody working on this upgrade will ask for your keys. Never act on messages telling you to migrate or register keys by clicking a link.</p>
        """
    },
    {
        "id": "s12",
        "title": "Sources",
        "sub": "Six primary sources, one secondary, one spec (EF, Vitalik, Guillemet, Preston, jchaskin22, donnoh + Drake secondary)",
        "img_alt": "Sources card with 8 entries: Drake (reported by outlets), Vitalik Buterin, Ethereum Foundation, consensus-specs PR #5975, Preston Van Loon, jchaskin22, donnoh_eth, Charles Guillemet (Ledger CTO)",
        "body": """
<p>Sources used in this article, with their status:</p>
<ul>
<li><strong>Ethereum Foundation (@ethereumfndn)</strong> — Dec 6 roadmap update: BN254 insecure, L1 not at risk, no action needed for ETH accounts. <em>Primary.</em></li>
<li><strong>Vitalik Buterin (@VitalikButerin)</strong> — Dec 6: BLS12-381 "maybe within nation-state reach, in any case no longer comfortably safe." <em>Primary.</em></li>
<li><strong>Charles Guillemet (@P3b7_)</strong>, Ledger CTO — Dec 6: CurveSmash 169 submitted / 0 accepted; Guillemet's own 78-bit calculation treats 2^108 RAM as zero cost (attacker-favourable). "Don't panic, don't trust, verify." <em>Primary.</em></li>
<li><strong>Justin Drake (@drakefjustin)</strong>, EF researcher — Dec 3 classical-attack claim (AI-found improvement in classical algorithms; details not published). <em>Reported by Coinotag, Forklog, Unchained, Bankless. Secondary source.</em></li>
<li><strong>Preston Van Loon (@preston_vanloon)</strong>, Prysm lead — Dec 12: consolidation adoption was low due to real costs (source validators stop attesting during merge); PQ threat resets that trade-off. <em>Primary.</em></li>
<li><strong>@jchaskin22</strong>, Ethereum researcher — Dec 12: "PQ sigs 23× larger AND aggregation is lost." <em>Primary.</em></li>
<li><strong>@donnoh_eth</strong> — Dec 12 tweet: 687k validators on 0x01, 28k on 0x02. <em>Primary.</em></li>
<li><strong><a href="https://github.com/ethereum/consensus-specs/pull/5975" target="_blank" rel="noopener noreferrer">consensus-specs PR #5975</a></strong> (Dec 8): 0x01 confirmed as an accepted credential type for PQ key registration alongside 0x02.</li>
</ul>
        """
    },
]

CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: system-ui, sans-serif; font-size: 16px; background: #0d0e14; color: #e0e3f0; line-height: 1.6; }
.wrap { max-width: 800px; margin: 0 auto; padding: 1.5rem 1rem; }
h1, h2, h3 { font-weight: 600; }
h1 { font-size: 1.6rem; color: #fff; margin-bottom: 0.4rem; }
.meta { font-size: 1rem; color: #9ba8cc; margin-bottom: 2rem; max-width: 68ch; }
.scene { margin-bottom: 3rem; border-bottom: 1px solid #1e2130; padding-bottom: 2.5rem; }
.scene:last-child { border-bottom: none; }
.scene-num { font-size: 0.8rem; color: #8a92b2; font-family: monospace; text-transform: uppercase; letter-spacing: 0.08em; }
.scene h2 { font-size: 1.15rem; font-weight: 600; color: #c8d4ff; margin: 0.3rem 0 0.2rem; }
.scene .sub { font-size: 0.9rem; color: #8898c0; margin-bottom: 1rem; }
.scene-img { display: block; width: 100%; max-width: 640px; border-radius: 6px; margin: 1rem 0; border: 1px solid #1e2130; }
.scene p { margin-bottom: 0.8rem; font-size: 1rem; max-width: 68ch; }
.scene ul, .scene ol { margin: 0.6rem 0 0.8rem 1.4rem; font-size: 1rem; }
.scene li { margin-bottom: 0.4rem; max-width: 68ch; }
.def { background: #131520; border-left: 3px solid #3a4480; padding: 0.6rem 0.8rem; border-radius: 0 4px 4px 0; font-size: 0.9rem; color: #9ba8cc; margin-top: 0.6rem; max-width: 68ch; }
.tag { display: inline-block; padding: 0.1em 0.5em; border-radius: 3px; font-size: 0.8rem; font-weight: 600; }
.tag.red { background: #3d1010; color: #ff6060; }
.tag.amber { background: #2d2200; color: #f2c230; }
.tag.green { background: #0d2d16; color: #2fb36d; }
a { color: #6a9fff; }
a:focus-visible, button:focus-visible { outline: 2px solid #6a9fff; outline-offset: 2px; }
@media (max-width: 480px) { h1 { font-size: 1.3rem; } .scene h2 { font-size: 1rem; } }
"""

sections = []
for i, s in enumerate(SCENES, 1):
    sections.append(f"""
  <section class="scene" id="{s['id']}">
    <div class="scene-num">Scene {i:02d} · {s['id']}</div>
    <h2>{s['title']}</h2>
    <div class="sub">{s['sub']}</div>
    {img(s['id'], s['img_alt'])}
    {s['body'].strip()}
  </section>""")

html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Ethereum Validator Keys: Scene by Scene</title>
<style>{CSS}</style>
</head>
<body>
<div class="wrap">
  <h1>Ethereum Validator Keys: Scene by Scene</h1>
  <p class="meta">Illustrated companion to the explainer film · ChimericLabs · 2026-12-14</p>
  {''.join(sections)}
</div>
<!-- share:bar --><div class="share" role="group" aria-label="Share this page">
<span class="share-h">Share</span>
<a href="https://x.com/intent/post?text=Ethereum%20Validator%20Keys%3A%20Scene%20by%20Scene&amp;url=https%3A%2F%2Fchimericlabs.xyz%2Fresearch%2Fvalidator-keys%2Fval-eth-article.html" target="_blank" rel="noopener noreferrer">Share on X</a>
<button type="button" data-copy="https://chimericlabs.xyz/research/validator-keys/val-eth-article.html" hidden>Copy link</button>
</div>
<!-- /share:bar -->
</body>
</html>
"""

OUT.write_text(html)
print(f"Written: {OUT}  ({OUT.stat().st_size // 1024} KB)")
