#!/usr/bin/env python3
"""Build a Florida-only rocket launch calendar from Next Spaceflight's feed.

Source: Next Spaceflight's public Google Calendar (nextspaceflight.com/calendar).
Output: cape_canaveral_launches.ics in this repo, served to Google Calendar at
https://raw.githubusercontent.com/modest-melody/launch_calendar/main/cape_canaveral_launches.ics

Usage:
    python3 update_calendar.py                 # download feed, rebuild the .ics
    python3 update_calendar.py --push          # ...then commit and push if it changed
    python3 update_calendar.py --input FILE    # use a saved feed instead of downloading

Standard library only, no pip installs needed.
"""

import argparse
import re
import subprocess
import sys
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

FEED_URL = (
    "https://calendar.google.com/calendar/ical/"
    "nextspaceflight.com_l328q9n2alm03mdukb05504c44%40group.calendar.google.com"
    "/public/basic.ics"
)
REPO_DIR = Path(__file__).resolve().parent
OUTPUT_FILE = REPO_DIR / "cape_canaveral_launches.ics"
RAW_FEED_COPY = REPO_DIR / "data" / "nextspaceflight_feed.ics"  # gitignored

# A launch counts as Florida if its LOCATION matches this.
FLORIDA_PATTERN = re.compile(r"Florida|Cape Canaveral|Kennedy Space Center", re.IGNORECASE)

# Reminders added to launches that have an exact time (not all-day "NET" dates).
# Note: Google Calendar ignores reminders inside subscribed feeds; other apps honor them.
ALARM_MINUTES = (30, 5)

CALENDAR_HEADER = [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//Filtered Cape Canaveral Launches//nextspaceflight.com//EN",
    "CALSCALE:GREGORIAN",
    "METHOD:PUBLISH",
    "X-WR-CALNAME:Cape Canaveral Rocket Launches",
    "X-WR-CALDESC:Florida launches from the Next Spaceflight calendar.",
    "X-WR-TIMEZONE:America/New_York",
]


# ---------- download ----------

def download_feed(url):
    request = urllib.request.Request(url, headers={"User-Agent": "launch_calendar/1.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8")


# ---------- parse ----------

def unfold(text):
    """Join iCalendar continuation lines (lines that start with a space or tab)."""
    return re.sub(r"\r?\n[ \t]", "", text)


def parse_events(text):
    """Return a list of events; each event is a dict of NAME -> (params, value)."""
    events, current = [], None
    for line in unfold(text).splitlines():
        if line == "BEGIN:VEVENT":
            current = {}
        elif line == "END:VEVENT":
            if current is not None:
                events.append(current)
            current = None
        elif current is not None and ":" in line:
            head, value = line.split(":", 1)
            name, _, params = head.partition(";")
            current[name.upper()] = (params, value)
    return events


def is_florida(event):
    _, location = event.get("LOCATION", ("", ""))
    return bool(FLORIDA_PATTERN.search(location))


# ---------- transform ----------

def is_all_day(event):
    params, _ = event["DTSTART"]
    return "VALUE=DATE" in params.upper()


def end_line(event):
    """Use the feed's DTEND, or make all-day events end the next day."""
    if "DTEND" in event:
        params, value = event["DTEND"]
        return prop("DTEND", params, value)
    params, value = event["DTSTART"]
    if is_all_day(event):
        next_day = datetime.strptime(value[:8], "%Y%m%d").date() + timedelta(days=1)
        return prop("DTEND", params, next_day.strftime("%Y%m%d"))
    start = datetime.strptime(value.rstrip("Z"), "%Y%m%dT%H%M%S")
    end = (start + timedelta(hours=1)).strftime("%Y%m%dT%H%M%S") + ("Z" if value.endswith("Z") else "")
    return prop("DTEND", params, end)


def prop(name, params, value):
    return f"{name};{params}:{value}" if params else f"{name}:{value}"


def clean_location(value):
    # "SLC-40\, Cape Canaveral SFS\, Florida\, USA" -> "SLC-40\, Cape Canaveral SFS"
    return re.sub(r"\\, Florida\\, USA$", "", value)


def details_url(event):
    _, description = event.get("DESCRIPTION", ("", ""))
    match = re.search(r"nextspaceflight\.com/launches/details/\d+", description)
    return f"https://{match.group(0)}" if match else None


def build_event(event):
    _, summary = event["SUMMARY"]
    _, uid = event["UID"]
    # DTSTAMP comes from LAST-MODIFIED (not "now") so the file only changes
    # when a launch actually changes. That keeps git commits meaningful.
    stamp = event.get("LAST-MODIFIED", event.get("CREATED"))[1]
    url = details_url(event)

    lines = [
        "BEGIN:VEVENT",
        f"UID:{uid}",
        f"SUMMARY:{summary}",
        prop("DTSTART", *event["DTSTART"]),
        end_line(event),
        f"DTSTAMP:{stamp}",
    ]
    for name in ("CREATED", "LAST-MODIFIED", "SEQUENCE", "STATUS"):
        if name in event:
            lines.append(prop(name, *event[name]))
    lines.append(f"LOCATION:{clean_location(event['LOCATION'][1])}")
    if url:
        lines.append(f"DESCRIPTION:More info: {url}")
        lines.append(f"URL:{url}")
    if not is_all_day(event):
        for minutes in ALARM_MINUTES:
            lines += [
                "BEGIN:VALARM",
                "ACTION:DISPLAY",
                f"DESCRIPTION:Launch Alert ({minutes} min): {summary}",
                f"TRIGGER:-PT{minutes}M",
                "END:VALARM",
            ]
    lines.append("END:VEVENT")
    return lines


def fold(line):
    """Split lines longer than 75 bytes, per the iCalendar spec."""
    out, chunk = [], ""
    for char in line:
        limit = 75 if not out else 74  # continuation lines start with a space
        if len((chunk + char).encode("utf-8")) > limit:
            out.append(chunk)
            chunk = char
        else:
            chunk += char
    out.append(chunk)
    return "\r\n ".join(out)


def build_calendar(events):
    events = sorted(events, key=lambda e: (e["DTSTART"][1], e["UID"][1]))
    lines = list(CALENDAR_HEADER)
    for event in events:
        lines += build_event(event)
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold(line) for line in lines) + "\r\n"


# ---------- git ----------

def git(*args):
    return subprocess.run(["git", *args], cwd=REPO_DIR, check=True, text=True, capture_output=True).stdout


def commit_and_push():
    if not git("status", "--porcelain", "--", OUTPUT_FILE.name).strip():
        print("No changes to the calendar. Nothing to push.")
        return
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    git("add", "--", OUTPUT_FILE.name)
    git("commit", "-m", f"Update {OUTPUT_FILE.name} from script {stamp}")
    git("push")
    print("Committed and pushed to GitHub.")


# ---------- main ----------

def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", type=Path, help="read the feed from this file instead of downloading it")
    parser.add_argument("--push", action="store_true", help="commit and push the .ics if it changed")
    args = parser.parse_args()

    if args.push:
        git("pull", "--ff-only")

    if args.input:
        feed = args.input.read_text(encoding="utf-8")
    else:
        feed = download_feed(FEED_URL)
        RAW_FEED_COPY.parent.mkdir(exist_ok=True)
        RAW_FEED_COPY.write_text(feed, encoding="utf-8")

    all_events = parse_events(feed)
    if not all_events:
        sys.exit("Feed had no events. Leaving the existing calendar untouched.")

    florida = [e for e in all_events if is_florida(e)]
    OUTPUT_FILE.write_bytes(build_calendar(florida).encode("utf-8"))

    today = date.today().strftime("%Y%m%d")
    upcoming = sum(1 for e in florida if e["DTSTART"][1][:8] >= today)
    print(f"Feed: {len(all_events)} launches. Florida: {len(florida)} ({upcoming} upcoming).")
    print(f"Wrote {OUTPUT_FILE.name}")

    if args.push:
        commit_and_push()


if __name__ == "__main__":
    main()
