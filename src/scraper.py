from playwright.sync_api import sync_playwright
import requests
import sqlite3
import re
import os
import time

URL = "https://play.prx.org/listen?uf=https%3A%2F%2Fpublicfeeds.net%2Ff%2F3492%2Ffeed-rss.xml"
DB_PATH = "output/gossip.db"

def init_db():
    os.makedirs("output", exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS episodes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            doc_url TEXT,
            transcript TEXT,
            scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    return conn

def already_scraped(conn, title):
    row = conn.execute("SELECT id FROM episodes WHERE title = ?", (title,)).fetchone()
    return row is not None

def extract_doc_id(url):
    match = re.search(r"/document/d/([a-zA-Z0-9_-]+)", url)
    return match.group(1) if match else None

def fetch_transcript(doc_id):
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    session = requests.Session()
    try:
        time.sleep(1)
        response = session.get(
            f"https://docs.google.com/document/d/{doc_id}/export?format=txt",
            headers=headers,
            timeout=10,
            allow_redirects=True
        )
        response.raise_for_status()
        return response.text.strip()
    except Exception as e:
        print(f"    Failed to fetch transcript: {e}")
        return ""

def save_episode(conn, title, doc_url, transcript):
    conn.execute(
        "INSERT INTO episodes (title, doc_url, transcript) VALUES (?, ?, ?)",
        (title, doc_url, transcript)
    )
    conn.commit()

def scrape_episodes():
    conn = init_db()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(URL)
        page.wait_for_selector("button[class*='EpisodeCard_title']", timeout=15000)
        episode_buttons = page.query_selector_all("button[class*='EpisodeCard_title']")
        print(f"Found {len(episode_buttons)} episodes\n")

        for i, button in enumerate(episode_buttons):
            title = button.inner_text().strip()
            print(f"[{i+1}/{len(episode_buttons)}] {title}")

            # Skip if already in the database
            if already_scraped(conn, title):
                print("    Already scraped, skipping...")
                continue

            # Snapshot current description before clicking
            old_desc = page.query_selector("div[class*='Episode_description']")
            old_html = old_desc.inner_html() if old_desc else ""

            page.evaluate("el => el.click()", button)

            # Wait for description content to change or appear
            try:
                if old_html:
                    page.wait_for_function(
                        """(oldHtml) => {
                            const el = document.querySelector("[class*='Episode_description']");
                            return el && el.innerHTML !== oldHtml;
                        }""",
                        arg=old_html,
                        timeout=5000
                    )
                else:
                    page.wait_for_selector("div[class*='Episode_description']", state="visible", timeout=5000)
            except Exception:
                print("    No description found, skipping...")
                save_episode(conn, title, "", "")
                continue

            # Extract Google Doc link
            doc_url = ""
            description = page.query_selector("div[class*='Episode_description']")
            if description:
                for link in description.query_selector_all("a[href]"):
                    href = link.get_attribute("href")
                    if href and "docs.google.com/document" in href:
                        doc_url = href
                        break

            # Fetch transcript
            doc_id = extract_doc_id(doc_url)
            transcript = fetch_transcript(doc_id) if doc_id else ""

            if not doc_url:
                print("    No Google Doc link found")
            else:
                print(f"    Got {len(transcript)} chars")

            # Save immediately — crash-safe
            save_episode(conn, title, doc_url, transcript)

        browser.close()
    conn.close()
    print("\nDone.")

if __name__ == "__main__":
    scrape_episodes()