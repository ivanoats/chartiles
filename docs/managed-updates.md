# Managed updates

Slice 3 of the [implementation plan](implementation-plan.md): a scheduled run
that notices NOAA's revisions, builds a candidate release, validates it, and
publishes it only when it is usable. [`pipeline/check_updates.py`](../pipeline/check_updates.py)
implements it. Activate a Python environment with
`python3 -m pip install -r pipeline/requirements-audit.txt` before running
the release check or `npm test`. The checker uses Shapely for catalog polygons.

```bash
python3 pipeline/check_updates.py --release pipeline/puget-sound-bands.json   # local check
python3 pipeline/check_updates.py --status                              # what is installed
python3 pipeline/check_updates.py --rollback                            # back to the prior release
```

`--store` names the release directory; the default is `web/public/charts`,
which [`publish_charts.py`](../pipeline/publish_charts.py) uploads. A run exits
non-zero when it needs a person: an incomplete catalog, a failed build, or a
withdrawn cell.

## One run

0. **Check coverage.** Stop if the installed region, bounds or ordered cell list differs from the configuration.
   `--change-coverage` overrides this once, to move to a new region. It keeps the
   raster and the prior region's release for rollback.
1. **Read the catalog.** A catalog that does not parse, or lists fewer than 90%
   of the cells the last complete one did, is incomplete. The run stops there
   and the release is not touched.
2. **Compare with the installed release.** The comparison is against the
   revisions the installed manifest was built from, not against the last run.
   Any number of missed runs is therefore one comparison, and a run after a
   failed one tries again.
3. **Flag what needs review.** A selected cell that is cancelled or no longer
   listed is a withdrawal. It blocks the build, since the selection has to
   change. For active unselected cells in the same usage bands, the checker
   intersects catalog polygons with the region, subtracting interior rings.
   Positive area counts as overlap. A shared edge or corner alone counts as
   adjacency. Neither changes the selection or triggers a build. Confirm
   candidates against actual ENC coverage before adding them.
4. **Do nothing when nothing changed.** With the same revisions and the same
   selection, nothing is downloaded or built, and the store is unchanged apart
   from `status.json`.
5. **Build a candidate** in its own workspace from the catalog that was
   compared ([`build.py`](../pipeline/build.py) `build_candidate`). Nothing in
   the store changes while it builds.
6. **Validate it.** The archive's size and SHA-256 must match its manifest. Its
   sources must be the configured cells at the compared revisions, and the
   build's tiling check must have run. A build that fails or a candidate that
   does not validate leaves the installed release as it was.
7. **Publish it.** The archive is copied into the store first and the manifest
   is switched last, by an atomic rename. Then `releases.json` records the
   release, and archives older than the retained releases are deleted.

## What a run records

`status.json`, beside the manifest:

| Field | What it holds |
| --- | --- |
| `installed_release` | the installed archive's SHA-256 |
| `built_at` | when it was built |
| `source_revisions` | each source cell's edition, update, issue date and compilation scale |
| `last_successful_check` | the last run after which the installed release was the catalog's current one |
| `coverage` | the region, its bounds and the number of cells |
| `download_bytes` | the archive's size: what a client downloads, since updates replace the whole archive |
| `previous_release` | the release a rollback returns to |
| `relevant_unselected` | all current unselected overlaps |
| `adjacent_unselected` | all current boundary-only contacts |
| `last_attempt` | when the last run happened, its outcome, the changed cells, withdrawals, newly relevant cells and the archive delta |

`last_attempt.newly_relevant` and `last_attempt.newly_adjacent` list cells
entering each category since the previous saved check. On upgrade, the five
[northern neighbors](deception-pass-expansion.md) move out of the old
overlap list and appear once as adjacent. A later change from touching to
overlapping appears as newly relevant.

`last_attempt.changed_cells` lists the catalog fields that changed for each source
cell. `last_attempt.archive` compares the archive itself: the previous and new
SHA-256 and size, and whether they are identical. They are kept apart because
neither predicts the other. A revision can leave every tile the same, and in
the run below an unchanged source rebuilt to a different archive.

## Rollback

`--rollback` returns the manifest to the retained prior release, after
checking that its archive is present and matches its checksum. It also holds
the sources of the release it left: a later run whose catalog still has those
revisions reports `held` and does not rebuild them. NOAA's next revision of any
selected cell releases normally. The test suite exercises a rollback end to end.

## Choices proposed here

[ADR 0012](adr/0012-managed-chart-updates.md) explains the schedule and
retention policy. The [workflow](../.github/workflows/chart-updates.yml)
checks daily at 11:17 UTC. It keeps two releases locally and leaves older
R2 archives alone. The Actions artifact lasts 14 days.

### First run and routine checks

1. Leave `CHARTS_UPLOAD` off. Set `CHARTS_URL` to
   `https://chartiles-data.ivanstorck.workers.dev/charts`. The default
   `CHART_CONFIG` is `pipeline/cape-flattery-to-border.json`. Install the pinned
   coverage dependencies as in CI for a local run. To replace the 120-cell map,
   follow the [border release steps](border-expansion.md#publish) instead.
2. Dispatch with **bootstrap** and **dry_run** selected. Bootstrap requires a
   valid manifest and two HTTP 404s for the absent history and status. Any
   other fetch error stops the job. Check the region, cell count, raster and
   planned writes. An unchanged check plans only the initial records.
3. Before authorizing writes, deploy the updated Worker. Its manifest response
   must include `X-Chart-Records: 1`. With approval, set `CHARTS_UPLOAD=true`
   and dispatch once with **bootstrap** selected and **dry_run** cleared.
   The upload step checks the published manifest again before writing.
4. Verify that `releases.json` starts with the published manifest and
   `status.json` names its digest. Leave **bootstrap** off from now on.
   Routine unchanged and held runs write only status. Failed checks keep
   their diagnostics in Actions. If records disagree, stop uploads and
   reconcile them against the still-published manifest before retrying.

### Rehearse a remote rollback

From a clean checkout with the dependencies installed, run

```bash
python3 -m pipeline.scheduled --url "$CHARTS_URL" --config pipeline/puget-sound-bands.json --rollback
```

This downloads and verifies the retained archive, restores the manifest
locally and prints the upload plan. Inspect the digest and held revisions.
Only after approval, repeat the command with `--publish-prepared` added in
the same checkout to publish the prepared files. Pause scheduled uploads
during a manual rollback. The next check holds the rejected revisions.

## Measured

On December 15, 2026, a local bootstrap dry run against the published
120-cell Puget Sound manifest and NOAA catalog returned `unchanged`.
It flagged `US5SEANF` through `US5SEANJ` for review. Only the initial
history and status records appeared in the upload plan.

A separate rebuild from the retained 120-cell snapshot with tippecanoe
2.79.0 on macOS checked 52,760 feature identities at zoom 16. The local
publication rehearsal validated the attached raster and restored the
published vector checksum on rollback. Neither run wrote to R2.


On 2026-12-15, with `pipeline/shilshole.json` and NOAA's live catalog, under
WSL (Ubuntu 24.04, GDAL 3.8.4, tippecanoe 2.49.0):

- The first run built and validated a release: 4 cells, a 493,815-byte
  archive, 922 features checked at zoom 16, in 32 s.
- The second run was `unchanged` in 1 s.
- With the installed manifest edited to an older update of `US5SEAHK`, the run
  rebuilt in 28 s and released. The source cell changed and the archive did too,
  493,817 bytes with a new SHA-256, although every source byte was the same:
  the rebuild is not byte-reproducible across workspaces.
- `--rollback` then returned to the first archive, whose checksum validated.
  The next run was `unchanged`.

The catalog that day listed 7,241 cells. For `pipeline/puget-sound.json`, five
active harbor cells meet the region and are not selected (`US5SEANF` to
`US5SEANJ`), and no selected cell is withdrawn.

These results come from tippecanoe 2.49 under WSL. A build with 2.79 in Actions
has not been run.

## Concurrent publication and recovery

I can have a release ready on my laptop and still be a release behind
by the time I upload it. Actions may have published while I was checking
the charts. [Scott pointed out](https://github.com/ivanoats/chartiles/pull/21#issuecomment-7781235898)
that taking turns alone doesn't catch that.

Both publishers use `locks/chart-publication` in the destination bucket.
Dry runs skip the lock and all writes. For uploads, set `R2_ACCESS_KEY_ID`
and `R2_SECRET_ACCESS_KEY` with bucket-scoped read and write access alongside
the Cloudflare account ID and Wrangler token. Use [AWS CLI v2.22.5 or later](https://github.com/aws/aws-cli/blob/2.22.5/CHANGELOG.rst).
Version 2.17.34 added `put-object --if-none-match`. We also need
`put-object --if-match`, added in 2.22.5.

The first publisher creates the lock with `If-None-Match: *`. Each subsequent
publisher replaces a released marker using its ETag. To release, the owner
writes a released marker conditioned on the ETag returned when it acquired
the lock. Each acquisition gets a unique ID so a later owner has a different
ETag. We use [conditional writes](https://developers.cloudflare.com/r2/api/s3/conditional-operations/)
for both steps. A late cleanup can't delete another publisher's lock.
The publisher checks the AWS CLI version before taking the lock. If a release
retry reports a conflict, only a matching released marker proves success.
Upgrade both publishers before resuming uploads. Older clients treat a
released marker as a held lock.

While holding the lock, Actions rechecks its saved baseline. The manual
publisher reads the destination manifest, history and status directly
from R2. A successful manual `check_updates.py --release` or `--rollback`
saves the default store’s manifest, history and status before and after
preparation in `build/manual-baseline.json`. Rechecking a prepared release
keeps the original baseline. A failed check saves that baseline for a retry
and blocks upload of the failed state. After a raster import, the managed check uses
the pre-import manifest from release history. The publisher checks both
snapshots under the lock, including for status-only updates. It clears the
local plan after upload. The published vector must still be the current or
previous local vector. The same tile checksum can represent
different source revisions. A standalone build can initialize an empty
bucket. To replace an existing release, start from the current published
records and prepare a managed release or rollback. If the baseline has
changed, refresh the local store and review the change again.

### Recover a stopped publisher

1. Pause scheduled and manual publication. Read `locks/chart-publication`
   in the private bucket. A released marker is normal. For a held lock,
   check the UTC acquisition time, host, process ID and Actions run ID
   when present. An empty lock may belong to an older client.
2. Confirm that the owning process and any upload subprocesses have
   stopped. A timeout or a hard kill can bypass cleanup. A transient
   release failure gets up to three attempts. A 412 on acquisition
   means another publisher won. Check credential and CLI errors separately.
3. Compare the manifest, releases, status and referenced archives. Reconcile
   partial writes before continuing. An interrupted request can also leave
   a released marker even if the job reported an error.
4. Only with both publishers stopped, remove a confirmed abandoned lock,
   then run a dry run before resuming. Locks never expire. Age alone
   can't tell us whether a writer can still upload.

A standalone build or raster import can leave local records out of date.
Run the managed check to reconcile them before publishing. Each release
keeps its own source revisions even when the vector checksum repeats.
The publisher verifies retained archives and uploads each distinct file
once. Managed builds also install the footprint audit before switching
the manifest. A new catalog revision during download stops the build
if the cell's embedded edition or applied update differs.
