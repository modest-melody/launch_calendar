# Rocket Launch Calendar

Florida rocket launches (Cape Canaveral SFS and Kennedy Space Center) as a subscribable calendar.

**Subscribe URL (Google Calendar → Other calendars → + → From URL):**

```
https://raw.githubusercontent.com/modest-melody/launch_calendar/main/cape_canaveral_launches.ics
```

## How it works

1. `update_calendar.py` downloads Next Spaceflight's public Google Calendar feed
   (from nextspaceflight.com/calendar).
2. It keeps only launches whose location is in Florida, cleans them up
   (full Next Spaceflight link, 30 and 5 minute reminders on launches with an exact time),
   and writes `cape_canaveral_launches.ics`.
3. With `--push`, it commits and pushes that file only if something changed.
   Google Calendar re-reads the raw GitHub URL on its own schedule (often several hours).

## Run it

```bash
python3 update_calendar.py          # rebuild the .ics locally
python3 update_calendar.py --push   # rebuild, then commit + push if it changed
./run.sh                            # same as --push, logs to data/last_run.log
```

No pip installs needed (standard library only).

## Files

| File | Purpose |
|---|---|
| `update_calendar.py` | Download, filter, build, and optionally push |
| `run.sh` | Wrapper for scheduled or startup runs |
| `cape_canaveral_launches.ics` | The published calendar |
| `data/` | Local only (gitignored): last raw feed and run log |

## Known limitation

Next Spaceflight's public calendar feed is not the full manifest. It carries only a
couple dozen launches worldwide and some stale entries, so most Starlink launches
never show up here.
