---
id: TASK-002
status: done
dependencies: []
---

# Migrate the library to SQLite for faster startup

## Outcome

Faster startup and library initialization should be the only user-visible
change. Preserve the UI, all displayed data, track order and playback behavior.
The reported time for roughly 1,800 tracks rose from under a second to about
five seconds.
Confirm how much of that delay comes from metadata reads. Measure the web UI
from the first library request until the loading message clears and the full
library is searchable. Splash and executable extraction time are out of scope.

## Architecture guidelines

- Use Python's standard-library `sqlite3` without additional database dependencies.
- Create a dedicated `src/twitch_spy/database/` package. Separate connection
  and transaction management, versioned schema migrations, library repository
  operations and the one-time legacy CSV import. Choose module names and
  internal organization to suit the implementation.
- Keep SQL in the package's Python modules. Bind query values using parameters.
- Expose library operations through repository methods. Keep SQL, connections
  and schema details out of business logic, download handlers and UI code.

## Storage and migration

Use SQLite as the source of truth for library reads and writes. Place the
database in the packaged app's persistent data directory. Proposed filename
and path on Windows are `%LOCALAPPDATA%\TwitchSpy\library.sqlite3`. Resolve
the root through the existing output directory in `main.py`, which defaults
to `desktop.user_data_dir()` on Windows and Linux. Keep explicit output
directories isolated with their own database. Leave media and artwork in place.

On first upgrade, import `storage/local_storage.txt`, `failed_downloads.txt`
and `failed_split.txt` from the existing library. Preserve error details and
resolve legacy paths using the current fallback rules. During that same
migration, use `read_mp3_metadata` on available tracks to recover missing
artist and duration from the MP3 and the original added date from its file
timestamp. Do this locally without rewriting files or fetching metadata online.

Commit records and migration progress together in resumable batches. Track
completion independently of nullable metadata. Preserve concurrent downloads
and keep the original CSV files untouched as a recovery copy. After migration,
stop reading and writing CSV. For new downloads and retries, persist the artist
from the same source used for embedded tags, final duration and added date
at completion.

## Ordering contract

Persist the effective pre-migration library position of each track separately
from its added date. Read in that explicit order across pages, regardless of
SQLite row IDs, migration batch order or metadata scan completion order. Keep
the original timestamp and duration precision. Never substitute migration time
for a missing date. Preserve how subsequent downloads and retries are ordered.

The current UI in `client/src/components/JobList.tsx` uses incoming order for
Library order and as the tie-breaker for every other mode. Missing sort keys
come last in either direction and retain their relative order.

## Acceptance

- [x] For an unchanged library, every track occupies exactly the same position
      before migration, after migration and after restart in each mode —
      Newest added, Oldest added, Shortest first, Longest first and Library order.
- [x] The same searches and status filters return identical ordered results,
      counts, titles, artists, URLs, artwork and statuses. Sort controls and
      defaults are unchanged. Sequential playback follows the same tracks.
- [x] Before marking the CSV import complete, reconcile every source record
      against SQLite by identity, status, stored fields and library position.
      Account for duplicates using existing application rules. On any mismatch,
      report the discrepancy, preserve the originals and leave the import
      incomplete and safe to resume.
- [x] Track schema versions with `PRAGMA user_version` separately from CSV
      import progress. Commit each schema change and its version together.
      Roll back a failed step and refuse to modify an unsupported newer schema.
- [x] If the database is corrupt or inaccessible, show an actionable error
      identifying its location. Preserve the database and backups. Never
      silently reset it, reimport stale CSV files or present an empty library.
- [x] A fresh installation creates an empty database without legacy files.
      The packaged app reuses it across restarts. A separate output directory
      cannot read or modify the default library.
- [x] After upgrade, all three legacy record types survive restart without
      the CSV files. Duplicate checks, failure details and retries still work.
      New downloads during migration survive without duplicates.
- [x] New downloads and successful retries keep their embedded tags and show
      the same metadata immediately and after restart, including multiple
      artists, Unicode and absent artist values.
- [x] Upgrading an existing library preserves tracks, paths, artwork links,
      statuses and original added dates. Interrupting and resuming migration
      neither duplicates entries nor rescans completed rows. Missing or
      unreadable files do not block other tracks or trigger repeated scans.
- [x] On subsequent launches with an unchanged library, loading the full
      list opens zero MP3s for metadata. Artist search, duration and sorting
      still work. Playback and on-demand artwork remain available.
- [x] Compare web UI loading to full searchable library on the same machine and
      roughly 1,800 tracks before and after the change. Record first migration
      separately from repeat launches and check whether repeat launches
      recover the reported sub-second experience.

## Verification

Before migration, capture the complete ordered track URLs and displayed data
for all five modes from the current app on the same files. Compare each list
position by position after upgrade and again after restart. Automate this
comparison with a multi-page fixture including equal and missing dates and
durations, fractional differences, repeated titles and library order that
differs from chronological order. Repeat with search and status filters.

Test fresh and upgraded packaged launches in isolated data directories.
Compare imported records against the legacy fixtures and interrupt a batch.
Inject an import mismatch with unchanged counts and verify completion is
blocked. Test a failed schema upgrade, a newer schema, a corrupt database
and denied access on isolated copies. Verify clear errors, intact source
data and successful retry once the cause is resolved.
Extend startup tests to count metadata reads across migration and restart.
Run `uv run pytest tests/test_library_startup.py tests/media_downloader`.
For UI timing, use a copy of the library, wait for the full count and verify
a search for an artist near the end of the list.

## Delivery and verification

[PR #26](https://github.com/TomsBicans/twitch-spy/pull/26) stores library
records and download results in SQLite. The one-time import preserves the
original CSV files. Subsequent launches load metadata directly from SQLite.
The UI still displays 48 cards initially. It requests up to 512 records
per subsequent page and checks sooner for a scan that is still running.

Tested implementation `6583a1f49000881ba400a7df696357ce326ae84c` against
`14121e3` on Windows. [Linux and Windows CI](https://github.com/TomsBicans/twitch-spy/actions/runs/51068667164)
passed on `95575a5`, which differs from the tested implementation only in
this task record.

- `uv run pytest tests/test_library_startup.py tests/media_downloader` passed 38 tests.
- `uv run --locked python scripts/build.py verify` passed 147 tests, frontend build and lint.
- Headless Edge library and playback queue checks passed. The multi-page fixture
  compares five sort modes with searches and status filters, including ties,
  fractional keys and missing values.
- The Windows build passed fresh profile, stale CSV, upgrade and restart checks.
  The packaged 1,600-track fixture served audio and lazy artwork. Download tests
  use a fake YouTube client with real MP3 frames and ID3 tags.
- On a copy of the installed library, all 1,726 ordered records matched, including
  paths and artwork associations. A warm baseline scan spent 1.32 of 1.50 s
  reading metadata. The first scan during a build was much slower at 16.30 s
  including 15.80 s of metadata reads. Migration made 1,715 reads and restart
  made zero.

The final Windows comparison used the same library copy and headless Edge.
Time starts at the first library request. The grid was ready when the loading
status had disappeared, all 1,726 records had arrived and the player reported
1,715 matching songs. Search timing includes entering an artist from record
1,724 and waiting for the matching card.

| Build | Grid ready | Search verified | Preparing message |
| --- | ---: | ---: | --- |
| CSV (2 runs) | 2,619–2,641 ms | 2,711–2,719 ms | Shown |
| First SQLite import | 2,479 ms | 2,679 ms | Shown |
| SQLite restart (3 runs) | 301–326 ms | 400–458 ms | Never shown |

On restart the backend restored the library in 30–40 ms. From browser
navigation the full grid took 532–579 ms. Timing excludes the splash screen.
All runs matched the captured ordered fields, with generated job IDs ignored.

## Desktop acceptance

The user confirmed that roughly 1,700 songs appeared immediately without
a visible preparation message. The splash screen remained responsive and
closed in about two to three seconds. Downloading a new song also worked.
