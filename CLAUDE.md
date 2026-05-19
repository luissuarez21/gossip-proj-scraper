# CLAUDE.md — Gossip Podcast Analysis Project
### Drop this file in the root of your gossip-proj-scraper repo before starting Claude Code

---

## 1. Who I Am & What This Project Is

I am a data science collaborator on an academic research project led by Alexandra Figueroa
(UC Berkeley, Haas School of Business). The project investigates how relational closeness
moderates moral judgments of workplace gossip (sharing vs. withholding). I am responsible
exclusively for the data science and analysis pipeline — not for writing the paper.

**My only task right now:** Run content analysis on podcast transcript data to provide
naturalistic (real-world) support for the study's hypotheses.

**The podcast:** A relationship/gossip-focused podcast scraped from:
https://play.prx.org/listen?uf=https%3A%2F%2Fpublicfeeds.net%2Ff%2F3492%2Ffeed-rss.xml

**The database:** `gossip.db` (SQLite) — one row per episode, columns include `id`,
`transcript`, and episode metadata. Transcripts are raw scraped text.

---

## 2. The Research Hypotheses I Am Supporting

All analysis should ultimately connect to one or more of these:

- **H1:** Gossipers (vs. withholders) are generally seen as less loyal.
- **H2:** Relational closeness *reverses* this — for close others, *withholding* is seen
  as less loyal than sharing. (The key moderation hypothesis.)
- **H3a:** Loyalty attributions mediate the link between gossip behavior and
  helping/ostracizing behavior.
- **H3b:** That mediated effect is itself moderated by relational closeness.
  (Moderated mediation.)

**What the podcast data contributes:** Ecological validity. It shows that in naturalistic
relationship discourse, loyalty-related moral language co-occurs with relational closeness
language — consistent with the lab findings.

---

## 3. Repo Structure

```
gossip-proj-scraper/
├── CLAUDE.md               ← this file
├── requirements.txt        ← Python dependencies
├── notebooks/              ← Jupyter notebooks (exploratory work)
├── src/                    ← Python source modules
│   └── (scraper files)
└── output/                 ← Analysis outputs, CSVs, plots
```

**Language:** Python only. No R. The R script in the project files is a reference
prototype that I am translating and improving in Python.

**Key libraries already in requirements.txt:**
- `playwright`, `requests`, `beautifulsoup4` — scraping (already done)
- `pandas` — data manipulation
- `matplotlib`, `seaborn` — visualization
- `vaderSentiment` — general sentiment (use cautiously; see Section 5)
- `anthropic` — Anthropic API for LLM-assisted analysis
- `jupyter` — notebooks

**Add as needed:** `nltk`, `spacy`, `scipy`, `scikit-learn`, `empath`

---

## 4. Analysis Pipeline — Ordered Task List

Work through these in order. Do not skip ahead.

### PHASE 1 — Data Integrity (Do this first, always)

**Task 1.1 — Spot-check the database**
```python
import sqlite3, pandas as pd
con = sqlite3.connect("gossip.db")
episodes = pd.read_sql("SELECT * FROM episodes LIMIT 5", con)
print(episodes.columns.tolist())
print(episodes['transcript'].iloc[0][:2000])  # first 2000 chars of one transcript
```
I need to know: column names, number of episodes, average transcript length, and whether
transcripts look clean or noisy.

**Task 1.2 — Validate the section extraction**
The R prototype extracted "relationship sections" using a regex between a "relationship"
header and an `[ad break]` or `[music]` marker. I need to verify this actually works on
the real transcripts before running any analysis. Manually inspect 10 extracted sections.

```python
import re
def extract_relationship_section(text):
    match = re.search(
        r'relationship[\s\S]*?\[(music|ad break)[^\]]*\]',
        text, re.IGNORECASE
    )
    return match.group(0) if match else None
```

If fewer than 50% of episodes yield a non-null section, the regex needs rethinking —
tell me and we will revise the extraction strategy together.

---

### PHASE 2 — Moral Foundations Dictionary (MFD2) Scoring

**Goal:** Score each extracted section on the 10 MFD2 dimensions:
`care.virtue`, `care.vice`, `fairness.virtue`, `fairness.vice`, `loyalty.virtue`,
`loyalty.vice`, `authority.virtue`, `authority.vice`, `sanctity.virtue`, `sanctity.vice`

**The dictionary file:** `mfd2_0.dic` — LIWC format. Parse it in Python.

**Task 2.1 — Parse the MFD2 dictionary**
Build a Python parser for the `.dic` LIWC format. The file structure is:
- A `%` delimiter separates the category ID map from the word list
- Format: `word\tcategory_id` (one per line, multiple IDs possible per word)
- Words may contain wildcards (`*` = prefix match)

```python
def parse_mfd2(filepath):
    """Returns dict: {category_name: [word_patterns]}"""
    # parse category map first, then word→category assignments
    # handle wildcard words (strip *, use str.startswith for matching)
    pass
```

**Task 2.2 — Score each episode section**
For each extracted section, tokenize (lowercase, remove punctuation, keep words only),
then count matches per MFD category. Normalize by total word count to get proportions.
Output: a DataFrame with one row per episode, columns = 10 MFD proportions + episode id.

**Key check:** Verify `loyalty.virtue` is not zero across all episodes before moving on.
If it is, there is likely a parsing issue with the dictionary.

---

### PHASE 3 — Closeness Operationalization

This is the most methodologically sensitive part. The goal is to measure how much each
episode's relationship-section discusses *close* vs. *distant* relationships.

**IMPORTANT:** Do NOT use a single broad closeness dictionary. Use a two-pole approach:

**Task 3.1 — Build two-pole closeness dictionary**

```python
closeness_dict = {
    "close_high": [
        "best friend", "close friend", "known each other", "been through",
        "always there", "tell everything", "confide", "trust", "loyal",
        "ride or die", "bonded", "intimate", "share everything",
        "grew up", "childhood friend", "forever", "tight", "sister", "brother",
        "my person", "we always", "each other", "together forever"
    ],
    "close_low": [
        "coworker", "colleague", "acquaintance", "barely know",
        "just met", "professional", "stranger", "not close",
        "distant", "formal", "supervisor", "work contact"
    ]
}
```

Score each episode section on both poles. The closeness index = close_high_prop - close_low_prop,
or alternatively the ratio. We will decide which after seeing distributions.

**Task 3.2 — Validate the closeness scores**
Print the top 5 and bottom 5 episodes by closeness index, and show a 200-word excerpt
from each. Do they feel intuitively more/less intimate? If not, revise the dictionary.

---

### PHASE 4 — Core Analysis

**Task 4.1 — Moral foundations profile plot**
Bar chart of mean MFD proportions across all episodes, virtue and vice paired side by side
for each of the 5 foundations. Save to `output/mfd_profile.png`.

This is the first deliverable for Alexandra. It shows what moral language dominates
relationship/gossip discourse in the wild.

**Task 4.2 — Closeness × Loyalty correlation**
The key ecological validity test for H2:

```python
from scipy import stats
r, p = stats.pearsonr(data['closeness_index'], data['loyalty_virtue_prop'])
print(f"r = {r:.3f}, p = {p:.4f}, n = {len(data)}")
```

Also run with `loyalty_vice_prop`. Report both. If p < .05 and r is in the expected
direction (closeness_index positively correlates with loyalty.virtue), that supports H2.

**Task 4.3 — Full MFD × Closeness correlation matrix**
Correlate closeness_index with all 10 MFD dimensions. This lets us see if closeness
language co-occurs with loyalty specifically (the theoretical prediction) vs. other
foundations (which would be noise).

Output: a heatmap saved to `output/mfd_closeness_heatmap.png`

**Task 4.4 — VADER sentiment check (use carefully)**
VADER is a general-purpose sentiment tool, not a moral foundations tool. Its output
(positive/negative/neutral/compound) tells us the *emotional valence* of sections, not
moral content. Use it only to characterize the corpus descriptively:
- Are relationship sections mostly negative in valence? (Expected, given the paper
  shows most recalled gossip is negatively valenced: 245/364 = 67%)
- Do high-closeness sections differ in sentiment from low-closeness sections?

Do NOT treat VADER sentiment as a proxy for loyalty or moral judgment.

---

### PHASE 5 — LLM-Assisted Analysis (Anthropic API)

The `anthropic` package is already in requirements.txt. Use it for tasks where
dictionary methods fall short.

**Task 5.1 — Closeness classification validation**
For a random sample of 30 episode sections, use Claude to independently rate relational
closeness on a 1-7 scale. Compare to our dictionary-based closeness_index.
If correlation > 0.5, our dictionary is valid. If < 0.3, revise it.

```python
import anthropic

client = anthropic.Anthropic()  # uses ANTHROPIC_API_KEY env var

def rate_closeness(text_excerpt):
    response = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=100,
        messages=[{
            "role": "user",
            "content": f"""Rate the relational closeness of the relationships discussed 
            in this podcast excerpt on a scale from 1 (strangers/acquaintances) to 
            7 (extremely close/intimate relationships). Respond with only a number.
            
            Excerpt: {text_excerpt[:500]}"""
        }]
    )
    return int(response.content[0].text.strip())
```

**Task 5.2 — Gossip instance tagging (stretch goal)**
Use Claude to tag whether each section contains: (a) a gossip instance, (b) who the
gossip is about (third party), (c) whether the gossiper shares or withholds.
This is a stretch goal — only pursue if Phase 4 results are promising.

---

## 5. Methodological Rules — Do Not Violate These

1. **Unit of analysis = episode section**, not the full transcript, not individual words.
2. **Always normalize** word counts by section length (use proportions, not raw counts).
3. **Never use VADER scores as moral judgment proxies** — they measure sentiment, not morality.
4. **The closeness dictionary needs two poles** — a single closeness pole has no discriminating power.
5. **Before any correlation**, check distributions with histograms. If severely skewed,
   use Spearman instead of Pearson. Log-transform proportions if needed.
6. **Always save outputs** to `output/` with descriptive filenames and a timestamp.
7. **All plots** need axis labels, a title, and `n = X` in the caption or title.
8. **Document what you find at each phase** in a running `output/analysis_log.md` before
   moving to the next phase. Do not proceed if a phase produces unexpected results
   without flagging it to me first.

---

## 6. What Success Looks Like

The final deliverable is a **1-2 page Supplementary Study** that Alexandra can append
to the paper. It needs:

- Sample description (N episodes, total words analyzed, podcast description)
- Method (section extraction, MFD scoring, closeness operationalization)
- Results (MFD profile plot + closeness × loyalty correlation)
- 2-3 sentence interpretation connecting findings to H2

We are NOT writing that yet. We are building the analysis pipeline first.

---

## 7. How to Work With Me in Claude Code

- **Ask before creating new files** outside the established structure.
- **Show me outputs** (print key stats, show plot previews) before saving.
- **Flag anomalies immediately** — e.g., if 0 episodes extract a relationship section,
  stop and tell me before trying to work around it.
- **One phase at a time.** Complete and validate each phase before starting the next.
- **When in doubt, do less.** A clean Phase 1-3 with solid validation beats a rushed
  Phase 1-5 with hidden bugs.

---

## 8. Claude Code Quick Start (if you haven't used it before)

**Install:**
```bash
# Requires Node.js 18+ and a paid Claude subscription (Pro or higher)
npm install -g @anthropic-ai/claude-code
```

**Start a session in this project:**
```bash
cd gossip-proj-scraper
claude
```

**First thing to type when Claude Code opens:**
```
Read CLAUDE.md and tell me what you understand the project to be, what phase we should 
start on, and what the first specific action is.
```

Claude Code will read this file automatically on startup. That first prompt confirms
it understood the context before touching any code.

**Useful Claude Code commands:**
- `/clear` — reset conversation, keeps CLAUDE.md context
- `claude --print "your task"` — non-interactive one-shot for scripting

---

*Last updated: May 2026 | Data science role only — analysis pipeline for Figueroa et al.*
