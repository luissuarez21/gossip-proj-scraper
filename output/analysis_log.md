# Analysis Log — Normal Gossip Podcast Project

---

## Phase 1 — Data Integrity (2026-05-19)

### Task 1.1 — Database Spot-Check

**Database:** `output/gossip.db`, table: `episodes`

| Metric | Value |
|--------|-------|
| Columns | `id`, `title`, `doc_url`, `transcript`, `scraped_at` |
| Total episodes | 105 |
| Empty transcripts | 4 |
| Non-empty | 101 |
| Avg transcript length | 55,547 chars |
| Min transcript length | 0 (empty) |
| Max transcript length | 96,472 chars |

Transcripts look clean: speaker-labeled turns (`Rachelle  \n`, `Kelsey  \n`, guest name), section breaks marked with `[music]`, `[music break]`, `[ad break]`, or `(music/ad break)`. No major noise observed.

---

### Task 1.2 (Extended) — Intro Section Extraction

**Alexandra Figueroa request:** Extract only the podcast intro segment — from the host's "What is your relationship with gossip?" question to the music/ad break — rather than using full transcripts.

**Why this is methodologically better:** The intro segment is a structured, comparable interview Q&A where every guest answers the same relationship-with-gossip question. Full transcripts contain the gossip narrative itself, which is topically noisier for measuring relational closeness language.

**Extraction script:** `src/extract_intro_sections.py`

**Anchor phrase:** `relationship (to|with) gossip` (regex, case-insensitive). Covers "what is your relationship with gossip?" and "what is your relationship to gossip?" — both phrasings used interchangeably across episodes.

**End marker:** First occurrence of `[music` or `(music` after the anchor (covers all variants: `[music]`, `[music break]`, `[ad break]`, `(music/ad break)`).

**Multi-anchor strategy:** 27/60 anchor-containing episodes had 2+ occurrences (host monologue references before the actual Q&A). Fixed by selecting the anchor occurrence with the **smallest distance to the next music break** — this reliably identifies the actual interview Q&A rather than incidental mentions.

**Paragraph walk-back:** From the selected anchor, the extractor walks back to the nearest paragraph boundary (`\n\n`) to include the host's full question.

**Cap:** Sections > 25,000 chars are flagged `section_too_long` — these are episodes where no music break appears near the intro Q&A, so the extraction would bleed into the full episode.

**Results:**

| Status | N |
|--------|---|
| `ok` — clean extraction | 55 |
| `no_anchor` — anchor phrase absent (bonus/special episodes) | 39 |
| `no_break_marker` — no music break found after anchor | 8 |
| `section_too_long` — break exists but > 25,000 chars away | 3 |
| **Total** | **105** |

**Clean yield: 55/105 episodes (52%), all 55 from non-empty transcripts.**

Section length distribution (ok episodes):
- Mean: 10,145 chars (~1,800 words)
- Min: 3,954 chars | Max: 20,580 chars
- 54/55 are under 20,000 chars

**Flagged anomalies:**
- 39 `no_anchor` episodes are predominantly bonus episodes, Q&A compilations, and announcements — they don't follow the standard interview format. Expected.
- 8 `no_break_marker` episodes likely use a different transcript format or the break was not captured during scraping.
- 3 `section_too_long` episodes (David Roth, Youngmi Mayer, Kalyn Kahler S2E2): these have the anchor but no nearby music break — the intro Q&A flows directly into the story without a structural separator. Excluded from analysis.

**Output files:**
- `output/gossip.db` → new table `intro_sections` (columns: id, title, doc_url, scraped_at, intro_section, extraction_status, section_length)
- `output/intro_sections.csv` (564 KB)

**Update (2026-05-19, v2):** Expanded anchor regex to `relationship(?:s)?\s+(?:is\s+)?(to|with)\s+gossip` (catches word-order variants like "relationship is with", "relationships with"). Added fallback end marker: `"are you ready to (do|hear|get into)"` for episodes without a music break. Result: **60 clean extractions** (up from 55).

**Next step:** Phase 2 — MFD2 scoring on the 60 extracted intro sections. Both MFD2 files are in repo root: `mfd2.0.dic` and `MFD2 - Sheet1.csv` (2,040 terms, 10 categories). CSV parses correctly after stripping malformed quoting.

---

## Phase 2 — MFD2 Scoring (2026-05-19)

**Script:** `src/score_mfd2.py`

**Dictionary source:** `MFD2 - Sheet1.csv` — 2,040 terms (1,930 single-word, 110 multi-word phrases up to 4 words). No wildcards — CSV is the fully-expanded form.

**Scoring approach (LIWC-style):**
- Clean text: lowercase, strip punctuation, normalize whitespace.
- Compile all terms as whole-word regex patterns; sort longest-first so multi-word phrases are matched before component single words.
- Find all non-overlapping matches; count per category.
- Normalize by total word count (proportions per episode section).

**Results — mean proportions across 60 episodes:**

| Category | Mean proportion |
|---|---|
| Care_Virtue | 0.00484 ← dominant |
| Care_Vice | 0.00085 |
| Fairness_Virtue | 0.00063 |
| Fairness_Vice | 0.00039 |
| **Loyalty_Virtue** | **0.00281** |
| Loyalty_Vice | 0.00014 |
| Authority_Virtue | 0.00131 |
| Authority_Vice | 0.00006 |
| Sanctity_Virtue | 0.00281 |
| Sanctity_Vice | 0.00243 |

**Key check passed:** 55/60 episodes have non-zero Loyalty_Virtue. 5 episodes score exactly 0 — these are episodes where the host discussion stays in journalistic/professional framing with no group/family/alliance language (confirmed by manual inspection).

**Notable patterns:**
- Care_Virtue dominates — expected for a podcast centered on relationship discourse.
- Loyalty_Virtue ties Sanctity_Virtue as 2nd-ranked foundation.
- Sanctity_Vice (0.00243) is elevated relative to other vice categories. Likely due to adult conversational register — casual profanity and bodily references in the podcast trigger Sanctity_Vice terms. Flag for method write-up.
- Loyalty_Vice is near-zero (0.00014) — very little explicit disloyalty/betrayal language in the intro sections.

**Spot-check validation:**
- Top Loyalty_Virtue: "Leave 'em a Little Bit Broke with Laci Mosley" (0.0168) — driven by "family" (21×) and "wife" (8×). Guest discusses scammers targeting family/romantic relationships. ✓
- Zero Loyalty_Virtue: "The Problem Is Certain Death with Allegra Frank" — guest frames gossip as journalism ("facts", "players", "packaging"). No loyalty language. ✓

**Output files:**
- `output/mfd2_scores.csv` — 60 rows × 12 columns (id, title, section_length, 10 proportions)
- `output/gossip.db` → `mfd2_scores` table

**Next step:** Phase 3 — Closeness operationalization. Build two-pole closeness dictionary and score each intro section.

---

## Phase 3 — Closeness Operationalization (2026-05-19)

**Dictionary:** Two-pole design (per research spec) — high-closeness and low-closeness terms scored separately, then differenced.

| Pole | Terms (n) | Examples |
|---|---|---|
| `close_high` | 22 | "best friend", "confide", "trust", "sister", "each other", "grew up" |
| `close_low` | 12 | "coworker", "colleague", "acquaintance", "stranger", "supervisor" |

**Closeness index** = `close_high_prop − close_low_prop` (both normalized by section word count)

**Results across 60 episodes:**

| Stat | Value |
|---|---|
| Mean | +0.00089 |
| Std | 0.00147 |
| Min | −0.00341 |
| Max | +0.00570 |
| Episodes with close_high = 0 | 15 / 60 |
| Episodes with close_low = 0 | 41 / 60 |

Most episodes score near zero — the distribution is narrow and right-skewed (more episodes discuss close relationships than distant ones, as expected for a relationship/gossip podcast).

**Validation (top 5 / bottom 5 inspection):**
- **Most intimate:** "A United Nations of Red Flags with Sam Sanders" — fires on "trust", "sister", "brother" ✓
- **Most distant:** "Podcast Famous with Brian Park" — fires on "colleague", "acquaintance", "stranger" with minimal high-closeness terms ✓
- Scores feel directionally correct. Proceed to Phase 4.

**Methodological note:** 15/60 episodes have zero close_high hits, 41/60 have zero close_low hits. The closeness index has limited variance. Before correlating with loyalty in Phase 4, check distribution and consider whether Spearman is more appropriate than Pearson.

**Output files:**
- `output/closeness_scores.csv`
- `output/gossip.db` → `closeness_scores` table

**Notebook:** `notebooks/analysis.ipynb` updated to reflect Phases 1–3 + VADER setup. All phases have markdown headers, comments, and plot outputs saving to `output/`.

**Next step:** Phase 4 — Core analysis: MFD profile plot (Task 4.1, first deliverable for Alex), closeness × loyalty correlation (Task 4.2), full correlation matrix heatmap (Task 4.3).

---

## Phase 4 — Core Analysis (2026-05-19)

**Distribution check:** All MFD proportions and closeness_index are non-normal (Shapiro-Wilk p < .05 for every variable, several with extreme right skew). Spearman rank correlation used throughout per CLAUDE.md rule #5.

### Task 4.1 — MFD Profile Plot
Saved to `output/mfd_profile.png`. Care_Virtue dominates; Loyalty_Virtue is 2nd/3rd. First deliverable ready for Alex.

### Task 4.2 — Closeness × Loyalty Correlation

| Pair | Spearman rho | p-value | Significant? |
|---|---|---|---|
| closeness × Loyalty_Virtue | +0.089 | 0.5012 | No (ns) |
| closeness × Loyalty_Vice | −0.163 | 0.2141 | No (ns) |

Pearson: r = −0.028 (p=.831) for virtue, r = −0.140 (p=.286) for vice. Neither approach yields significance.

### Task 4.3 — Full MFD × Closeness Heatmap
No significant correlations across all 10 MFD dimensions (all p > .12). Heatmap saved to `output/mfd_closeness_heatmap.png`.

---

### ⚠️ FLAG — Phase 4 Results Are Null (Stop Before Phase 5)

**The closeness × loyalty correlation does not reach significance.** Direction for Loyalty_Virtue is positive (rho = +0.089) which is consistent with H2, but effect size is very small and p = .50.

**Likely causes — in order of probability:**

1. **Measurement problem (closeness dictionary):** Closeness_index has near-zero variance (std = 0.00147; 15/60 episodes score zero on the high pole). The 22-term close_high dictionary is too sparse to discriminate episodes in this corpus. This is the most likely cause.

2. **Structural homogeneity of intro sections:** Every guest answers the same question ("What is your relationship with gossip?"), so relationally intimate language does not vary much across episodes by design. The intro section may not be the right unit for measuring closeness variance.

3. **Power:** n=60 with rho~0.09 requires n≈800 for 80% power at α=.05. We are severely underpowered even if the true effect exists.

**What this means:** Cannot yet support H2 from the dictionary-based closeness measure. This is a measurement issue, not necessarily a substantive null.

**Recommended next steps (to discuss with Alex):**
- **Option A:** Use Claude (Phase 5, Task 5.1) to rate relational closeness on a 1–7 scale for all 60 intro sections. This is a more valid measure and will also validate whether the dictionary is the problem.
- **Option B:** Expand the closeness dictionary with terms that appear frequently in this specific corpus (data-driven approach).
- **Option C:** Reframe the analysis — use the full transcript instead of the intro section, since the gossip narrative itself may show more closeness variation.

**Do not interpret current null as a substantive finding.** Do not write up Phase 4 results for Alex yet.

---
