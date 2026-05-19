"""
Extract the 'relationship with gossip' intro section from each episode transcript.

Structure targeted:
  HOST: "What is your relationship with/to gossip?"
  GUEST: [response]
  ...conversation continues...
  [music] or (music/ad break)   <-- end marker

Strategy:
  - Find all occurrences of 'relationship(s) [is] (to|with) gossip' in the transcript.
    Covers phrasings: "relationship with", "relationship to", "relationship is with",
    "relationship is to", "relationships with" — all used across episodes.
  - Pick the occurrence with the smallest distance to the next end marker.
  - End markers (in order of preference by proximity):
      Primary:  [music  or  (music  — the standard structural break
      Fallback: "are you ready to (do|hear|get into)" — host transition to the story,
                used in episodes where no music break separates the intro from the story.
  - Walk back to the nearest paragraph boundary to include the host's question.
  - Sections > 25,000 chars are flagged as 'section_too_long'.

Output:
  - Adds 'intro_sections' table to output/gossip.db
  - Saves output/intro_sections.csv
"""

import sqlite3
import re
import sys
import pandas as pd
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

DB_PATH = Path("output/gossip.db")
CSV_PATH = Path("output/intro_sections.csv")
MAX_SECTION_CHARS = 25_000

ANCHOR_RE = re.compile(r"relationship(?:s)?\s+(?:is\s+)?(to|with)\s+gossip", re.IGNORECASE)
BREAK_RE = re.compile(r"(\[music|\(music)", re.IGNORECASE)
FALLBACK_END_RE = re.compile(r"are you ready to\s+(do|hear|get into|start|jump)", re.IGNORECASE)


def extract_intro_section(text: str) -> tuple[str | None, str]:
    anchors = list(ANCHOR_RE.finditer(text))
    if not anchors:
        return None, "no_anchor"

    best_section = None
    best_distance = float("inf")

    for anchor in anchors:
        anchor_pos = anchor.start()
        # Collect candidate end positions: primary (music break) and fallback
        candidates = []
        m = BREAK_RE.search(text, anchor_pos)
        if m:
            candidates.append(m.start())
        m = FALLBACK_END_RE.search(text, anchor_pos)
        if m:
            candidates.append(m.start())
        if not candidates:
            continue
        end_pos = min(candidates)
        distance = end_pos - anchor_pos
        if distance < best_distance:
            best_distance = distance
            preceding = text[:anchor_pos]
            para_break = max(preceding.rfind("\n\n"), preceding.rfind("\r\n\r\n"))
            section_start = para_break + 2 if para_break != -1 else 0
            best_section = text[section_start:end_pos].strip()

    if best_section is None:
        return None, "no_break_marker"

    if len(best_section) > MAX_SECTION_CHARS:
        return None, "section_too_long"

    return best_section, "ok"


def main():
    con = sqlite3.connect(DB_PATH)
    episodes = pd.read_sql(
        "SELECT id, title, doc_url, scraped_at, transcript FROM episodes", con
    )

    results = []
    for _, ep in episodes.iterrows():
        transcript = ep["transcript"] or ""
        section, status = extract_intro_section(transcript)
        results.append(
            {
                "id": ep["id"],
                "title": ep["title"],
                "doc_url": ep["doc_url"],
                "scraped_at": ep["scraped_at"],
                "intro_section": section,
                "extraction_status": status,
                "section_length": len(section) if section else 0,
            }
        )

    df = pd.DataFrame(results)

    # --- Summary ---
    print("=== EXTRACTION SUMMARY ===")
    print(df["extraction_status"].value_counts().to_string())
    ok = df[df["extraction_status"] == "ok"]
    print(f"\nClean extractions : {len(ok)} / {len(df)} episodes")
    print(f"Avg section length: {ok['section_length'].mean():.0f} chars")
    print(f"Min / Max         : {ok['section_length'].min()} / {ok['section_length'].max()}")

    print("\n=== FLAGGED EPISODES ===")
    flagged = df[df["extraction_status"] != "ok"][["title", "extraction_status"]]
    print(flagged.to_string(index=False))

    # --- Write to SQLite ---
    df.drop(columns=["transcript"], errors="ignore").to_sql(
        "intro_sections", con, if_exists="replace", index=False
    )
    con.close()
    print(f"\nSaved 'intro_sections' table to {DB_PATH}")

    # --- Write CSV (exclude full transcript column, already not present) ---
    df.drop(columns=["transcript"], errors="ignore").to_csv(CSV_PATH, index=False)
    print(f"Saved {CSV_PATH}")

    # --- Spot-check: print one extracted section ---
    sample = ok.sample(1, random_state=42).iloc[0]
    print(f"\n=== SPOT-CHECK: {sample['title']} ({sample['section_length']} chars) ===")
    print(sample["intro_section"][:1500])
    print("...")


if __name__ == "__main__":
    main()
