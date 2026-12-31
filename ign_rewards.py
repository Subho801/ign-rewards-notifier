import json
import os
from datetime import datetime
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

# ==========================
# Configuration
# ==========================

URL = "https://www.ign.com/rewards"

WEBHOOK = os.getenv("DISCORD_WEBHOOK")

DB_FILE = "posted_rewards.json"

DRY_RUN = os.getenv("DRY_RUN") == "1"

# Replace these with your own images
AUTHOR_ICON = "https://file.garden/afbSsuts32dZ5wSl/images%20(3).png"
FOOTER_ICON = "https://files.catbox.moe/qttqpy.png"

EMBED_COLOR = 0xBF1313


# ==========================
# Database
# ==========================

def load_posted():
    if not os.path.exists(DB_FILE):
        return []

    with open(DB_FILE, encoding="utf-8") as f:
        return json.load(f)


def save_posted(data):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


# ==========================
# Helpers
# ==========================

def discord_timestamp(date_string):
    """
    Converts:
    08.03.2026 at 10:30AM

    into

    <t:UNIX:F>
    <t:UNIX:R>

    IGN uses Pacific Time.
    """

    if not date_string or date_string == "Unknown":
        return "Unknown"

    try:
        dt = datetime.strptime(
            date_string,
            "%m.%d.%Y at %I:%M%p"
        )

        dt = dt.replace(
            tzinfo=ZoneInfo("America/Los_Angeles")
        )

        unix = int(dt.timestamp())

        return (
            f"<t:{unix}:F>\n"
            f"(<t:{unix}:R>)"
        )

    except Exception:
        return date_string


def availability_text(text):
    if not text:
        return "Unknown"

    return text


def fix_image_url(url):

    if not url:
        return ""

    return urljoin(URL, url)

def send_discord(title, image, end_date, availability):

    if not WEBHOOK:
        raise RuntimeError("DISCORD_WEBHOOK environment variable is missing.")

    embed = {
        "author": {
    "name": "IGN Rewards",
    "icon_url": AUTHOR_ICON
},

"title": title,
"url": URL,
        "color": EMBED_COLOR,

        "fields": [
            {
                "name": "⏰ Ends",
                "value": discord_timestamp(end_date),
                "inline": True
            },
            {
                "name": "Status",
                "value": availability_text(availability),
                "inline": True
            }
        ],

        "image": {
            "url": fix_image_url(image)
        },

        "footer": {
            "text": "Subho's IGN Rewards Informer",
            "icon_url": FOOTER_ICON
        },


        "url": URL
    }

    try:
        response = requests.post(
            WEBHOOK,
            json={
                "embeds": [embed]
            },
            timeout=30
        )

    except requests.RequestException:
        raise RuntimeError("Discord delivery failed") from None
    if response.status_code not in (200, 204):
        raise RuntimeError(f"Discord returned HTTP {response.status_code}")


def load_cards():
    from playwright.sync_api import sync_playwright, TimeoutError as BrowserTimeout

    selector = '[data-cy="rewardCard"]'
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        try:
            page = browser.new_page(locale="en-US")
            response = page.goto(URL, wait_until="domcontentloaded", timeout=45000)
            print("IGN navigation status:", response.status if response else "unknown")
            try:
                page.locator(selector + ' [data-cy="cardTitle"]').first.wait_for(
                    state="attached", timeout=20000
                )
            except BrowserTimeout:
                raise RuntimeError(
                    f"No reward titles on IGN page {page.title()!r}. Check access and selectors."
                ) from None
            return BeautifulSoup(page.content(), "lxml").select(selector)
        finally:
            browser.close()


print("Loading IGN Rewards in Chrome...")
cards = load_cards()
print(f"Found {len(cards)} rewards")

posted = load_posted()

new_count = 0

for card in cards:

    title = card.select_one('[data-cy="cardTitle"]')
    image = card.select_one('[data-cy="rewardImg"] img')
    end_date = card.select_one('[data-cy="endDate"]')
    availability = card.select_one('[data-cy="availability"]')

    if not title:
        continue

    reward = title.get_text(strip=True)

    if reward in posted:
        print(f"Skipping: {reward}")
        continue

    image_url = ""

    if image:
        image_url = image.get("src", "")

    end = (
        end_date.get_text(strip=True)
        if end_date
        else "Unknown"
    )

    region = (
        availability.get_text(strip=True)
        if availability
        else "Unknown"
    )

    print(f"NEW: {reward}")

    if not DRY_RUN:
        send_discord(reward, image_url, end, region)

    posted.append(reward)

    new_count += 1

if DRY_RUN:
    print(f"Preview: {new_count} new reward(s). No messages sent or history changed.")
elif new_count:
    save_posted(posted)
    print(f"Posted {new_count} new reward(s).")
