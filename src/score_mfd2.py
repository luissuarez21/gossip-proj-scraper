"""
Phase 2 — MFD2 scoring on extracted intro sections.

Scoring approach (LIWC-style):
  1. Clean text: lowercase, strip punctuation, normalize whitespace.
  2. Build compiled regex patterns for all 2,040 terms, sorted longest-first
     so multi-word phrases are tested before their component single words.
  3. For each episode section, find all non-overlapping whole-word matches.
  4. Count matches per category; normalize by total word count (proportions).

Output:
  - output/mfd2_scores.csv   — one row per episode, 10 category proportions
  - Prints a sanity-check table and confirms loyalty.virtue is non-zero.
"""

import re
import sys
import sqlite3
import pandas as pd
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

DB_PATH = Path("output/gossip.db")
CSV_IN  = Path("MFD2 - Sheet1.csv")
CSV_OUT = Path("output/mfd2_scores.csv")

CATEGORIES = [
    "Care_Virtue", "Care_Vice",
    "Fairness_Virtue", "Fairness_Vice",
    "Loyalty_Virtue", "Loyalty_Vice",
    "Authority_Virtue", "Authority_Vice",
    "Sanctity_Virtue", "Sanctity_Vice",
]


def load_mfd2(path: Path) -> pd.DataFrame:
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            inner = line.strip().lstrip('"').split('"')[0]
            parts = inner.split(",")
            rows.append(parts)
    cols = rows[0]
    df = pd.DataFrame(rows[1:], columns=cols)
    for col in cols[1:]:
        df[col] = (df[col].str.strip() == "X").astype(int)
    # Sort longest terms first so phrase matches take priority
    df["_n_words"] = df["DicTerm"].str.split().str.len()
    df = df.sort_values("_n_words", ascending=False).drop(columns="_n_words")
    return df


def build_term_map(mfd: pd.DataFrame) -> list[tuple[re.Pattern, list[str]]]:
    """Returns list of (compiled_pattern, [matching_category_names])."""
    term_map = []
    for _, row in mfd.iterrows():
        term = row["DicTerm"]
        cats = [c for c in CATEGORIES if row[c] == 1]
        if not cats:
            continue
        # Whole-word match; escape special regex chars in the term
        pattern = re.compile(r"\b" + re.escape(term) + r"\b", re.IGNORECASE)
        term_map.append((pattern, cats))
    return term_map


def clean_text(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^a-z\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def score_section(text: str, term_map: list) -> dict:
    cleaned = clean_text(text)
    total_words = len(cleaned.split())
    if total_words == 0:
        return {c: 0.0 for c in CATEGORIES}

    # Track matched character spans to avoid double-counting
    matched_spans: list[tuple[int, int]] = []
    counts = {c: 0 for c in CATEGORIES}

    for pattern, cats in term_map:
        for m in pattern.finditer(cleaned):
            start, end = m.start(), m.end()
            # Skip if this span overlaps an already-matched span
            if any(start < ms[1] and end > ms[0] for ms in matched_spans):
                continue
            matched_spans.append((start, end))
            for cat in cats:
                counts[cat] += 1

    return {c: counts[c] / total_words for c in CATEGORIES}


def main():
    print("Loading MFD2 dictionary...")
    mfd = load_mfd2(CSV_IN)
    term_map = build_term_map(mfd)
    n_multi = (mfd["DicTerm"].str.split().str.len() > 1).sum()
    print(f"  {len(term_map)} terms loaded ({n_multi} multi-word phrases)")

    print("Loading intro sections...")
    con = sqlite3.connect(DB_PATH)
    sections = pd.read_sql(
        "SELECT id, title, intro_section, section_length FROM intro_sections WHERE extraction_status='ok'",
        con,
    )
    con.close()
    print(f"  {len(sections)} episodes to score")

    print("Scoring...")
    score_rows = []
    for _, row in sections.iterrows():
        scores = score_section(row["intro_section"], term_map)
        score_rows.append({"id": row["id"], "title": row["title"],
                           "section_length": row["section_length"], **scores})

    df = pd.DataFrame(score_rows)

    # --- Sanity checks ---
    print("\n=== MFD2 SCORE SUMMARY (means across 60 episodes) ===")
    means = df[CATEGORIES].mean()
    for cat, val in means.items():
        bar = "█" * int(val * 2000)
        print(f"  {cat:<22s} {val:.5f}  {bar}")

    print("\n=== KEY CHECK: loyalty.virtue non-zero? ===")
    lv_zeros = (df["Loyalty_Virtue"] == 0).sum()
    print(f"  Episodes with Loyalty_Virtue = 0: {lv_zeros} / {len(df)}")
    if lv_zeros == len(df):
        print("  WARNING: ALL loyalty.virtue scores are zero — likely a parsing issue!")
    else:
        print("  OK — loyalty.virtue is non-zero in at least some episodes.")

    print("\n=== TOP 5 episodes by Loyalty_Virtue ===")
    top_loyalty = df.nlargest(5, "Loyalty_Virtue")[["title", "Loyalty_Virtue", "Loyalty_Vice"]]
    print(top_loyalty.to_string(index=False))

    print("\n=== BOTTOM 5 episodes by Loyalty_Virtue ===")
    bottom_loyalty = df.nsmallest(5, "Loyalty_Virtue")[["title", "Loyalty_Virtue", "Loyalty_Vice"]]
    print(bottom_loyalty.to_string(index=False))

    df.to_csv(CSV_OUT, index=False)
    print(f"\nSaved {CSV_OUT}")

    con = sqlite3.connect(DB_PATH)
    df.to_sql("mfd2_scores", con, if_exists="replace", index=False)
    con.close()
    print(f"Saved 'mfd2_scores' table to {DB_PATH}")


if __name__ == "__main__":
    main()
