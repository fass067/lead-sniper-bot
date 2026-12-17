import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

STATE_FILE = Path("seen.json")
MAX_SEEN = 500
MAX_ALERTS_PER_RUN = 5

USER_AGENT = os.getenv(
    "SNIPER_USER_AGENT",
    "python:lead-sniper-bot:v1.0 (by /u/fass0678)",
)

# Skills / topics that match your exact stack
SKILL_KEYWORDS = [
    "n8n",
    "esp32",
    "esp-idf",
    "arduino",
    "stm32",
    "embedded",
    "firmware",
    "iot",
    "wokwi",
    "python",
    "whatsapp",
    "telegram",
    "webhook",
    "automation",
    "ai agent",
    "rag",
    "chatbot",
    "scraper",
    "scraping",
    "make.com",
    "zapier",
    "api integration",
]

# Buying / hiring intent signals
HIRING_KEYWORDS = [
    "hiring",
    "looking for",
    "seeking",
    "need a ",
    "need an ",
    "need help",
    "freelance",
    "freelancer",
    "subcontract",
    "contractor",
    "willing to pay",
    "fixed price",
    "budget",
    "paid",
    "quote",
    "developer",
    "engineer",
    "builder",
    "partner",
]

# Noise / self-promo / bad-fit exclusions
EXCLUDE_KEYWORDS = [
    "[for hire]",
    "for hire",
    "[offer]",
    "[available]",
    "available for hire",
    "open to work",
    "open to collabs",
    "us only",
    "us-only",
    "u.s. only",
    "based in the us",
    "must be in the us",
    "india only",
    "unpaid",
    "equity only",
    "commission only",
    "commission-based",
    "revenue share only",
    "portuguese required",
    "german speaking",
    "spanish required",
    "senior",
    "staff engineer",
    "principal",
    "director",
    "manager",
]

FEEDS = [
    {
        "name": "n8n Jobs",
        "url": "https://community.n8n.io/c/jobs/13.rss",
        "mode": "n8n_jobs",
        "delay": 0,
    },
    {
        "name": "r/forhire",
        "url": "https://www.reddit.com/r/forhire/new.rss",
        "mode": "reddit_forhire",
        "delay": 3,
    },
    {
        "name": "r/n8n",
        "url": "https://www.reddit.com/r/n8n/new.rss",
        "mode": "reddit_n8n",
        "delay": 3,
    },
    {
        "name": "r/esp32",
        "url": "https://www.reddit.com/r/esp32/new.rss",
        "mode": "reddit_hardware",
        "delay": 3,
    },
    {
        "name": "r/arduino",
        "url": "https://www.reddit.com/r/arduino/new.rss",
        "mode": "reddit_hardware",
        "delay": 3,
    },
    {
        "name": "r/slavelabour",
        "url": "https://www.reddit.com/r/slavelabour/new.rss",
        "mode": "reddit_slavelabour",
        "delay": 3,
    },
]


def clean_text(raw: str) -> str:
    if not raw:
        return ""
    text = html.unescape(raw)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def fetch_xml(url: str) -> bytes | None:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.read()
    except (urllib.error.URLError, TimeoutError) as exc:
        print(f"[WARN] Failed to fetch {url}: {exc}")
        return None


def parse_feed(xml_bytes: bytes) -> list[dict]:
    items = []
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        print(f"[WARN] XML parse error: {exc}")
        return items

    # RSS 2.0 (<channel><item>...)
    for item in root.findall(".//item"):
        title = clean_text(item.findtext("title", ""))
        link = (item.findtext("link") or "").strip()
        guid = (item.findtext("guid") or link).strip()
        desc = clean_text(item.findtext("description", ""))
        if title and link:
            items.append({"id": guid, "title": title, "link": link, "summary": desc})

    # Atom (<feed><entry>...) — used by Reddit
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    for entry in root.findall("atom:entry", ns):
        title = clean_text(entry.findtext("atom:title", "", ns))
        entry_id = (entry.findtext("atom:id", "", ns) or "").strip()
        link_el = entry.find("atom:link[@rel='alternate']", ns) or entry.find("atom:link", ns)
        link = (link_el.attrib.get("href", "") if link_el is not None else "").strip()
        content = entry.findtext("atom:content", "", ns) or entry.findtext("atom:summary", "", ns)
        desc = clean_text(content)
        if title and link:
            items.append({"id": entry_id or link, "title": title, "link": link, "summary": desc})

    return items


def has_any(text: str, keywords: list[str]) -> bool:
    return any(kw in text for kw in keywords)


def is_match(mode: str, title: str, summary: str) -> bool:
    t = title.lower()
    full = f"{t} {summary.lower()}"

    if has_any(full, EXCLUDE_KEYWORDS):
        return False

    if mode == "n8n_jobs":
        if "guidelines" in t or "about the jobs category" in t:
            return False
        return has_any(full, HIRING_KEYWORDS)

    if mode == "reddit_forhire":
        if "[hiring]" not in t and "hiring" not in t:
            return False
        return has_any(full, SKILL_KEYWORDS)

    if mode == "reddit_n8n":
        return has_any(
            full,
            [
                "hiring",
                "looking for a freelancer",
                "looking for an n8n",
                "willing to pay",
                "budget",
                "paid project",
                "subcontract",
            ],
        )

    if mode == "reddit_hardware":
        return has_any(
            full,
            ["hiring", "willing to pay", "paid", "budget", "freelance", "subcontract", "contract"],
        ) and has_any(full, ["esp32", "arduino", "firmware", "embedded", "iot", "sensor"])

    if mode == "reddit_slavelabour":
        if "[task]" not in t:
            return False
        return has_any(full, SKILL_KEYWORDS)

    return False


def load_seen() -> list[str]:
    if not STATE_FILE.exists():
        return []
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return list(data.get("seen", []))
    except Exception:
        return []


def save_seen(seen_list: list[str]) -> None:
    trimmed = seen_list[-MAX_SEEN:]
    STATE_FILE.write_text(
        json.dumps({"seen": trimmed}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def send_telegram(token: str, chat_id: str, text: str) -> bool:
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = urllib.parse.urlencode(
        {
            "chat_id": chat_id,
            "text": text,
            "disable_web_page_preview": "true",
        }
    ).encode("utf-8")
    req = urllib.request.Request(url, data=payload, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status == 200
    except Exception as exc:
        print(f"[ERROR] Telegram send failed: {exc}")
        return False


def format_alert(source: str, item: dict) -> str:
    snippet = item["summary"][:240].strip()
    if len(item["summary"]) > 240:
        snippet += "..."
    return (
        f"🎯 NOUVEAU LEAD [{source}]\n"
        f"📌 {item['title']}\n\n"
        f"{snippet}\n\n"
        f"🔗 {item['link']}"
    )


def main() -> int:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    dry_run = os.getenv("DRY_RUN", "0") == "1"

    if not dry_run and (not token or not chat_id):
        print("[ERROR] Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID.")
        return 1

    seen_list = load_seen()
    seen_set = set(seen_list)
    new_matches = []

    for feed in FEEDS:
        if feed.get("delay", 0) > 0:
            time.sleep(feed["delay"])
        xml_bytes = fetch_xml(feed["url"])
        if not xml_bytes:
            continue
        entries = parse_feed(xml_bytes)
        print(f"[INFO] {feed['name']}: fetched {len(entries)} entries")
        for item in entries:
            item_id = item["id"]
            if item_id in seen_set:
                continue
            seen_set.add(item_id)
            seen_list.append(item_id)
            if is_match(feed["mode"], item["title"], item["summary"]):
                new_matches.append((feed["name"], item))

    print(f"[INFO] Matched {len(new_matches)} new lead(s).")

    sent_count = 0
    for source, item in new_matches[:MAX_ALERTS_PER_RUN]:
        msg = format_alert(source, item)
        if dry_run:
            print("--- DRY RUN ALERT ---")
            print(msg)
            sent_count += 1
        else:
            if send_telegram(token, chat_id, msg):
                sent_count += 1

    if not dry_run:
        save_seen(seen_list)

    print(f"[INFO] Done. Alerts sent: {sent_count}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
