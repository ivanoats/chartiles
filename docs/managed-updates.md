# Managed updates

Slice 3 of the [implementation plan](implementation-plan.md): a scheduled run
that notices NOAA's revisions, builds a candidate release, validates it, and
publishes it only when it is usable. [`pipeline/check_updates.py`](../pipeline/check_updates.py)
implements it.

```bash
python3 pipeline/check_updates.py --release pipeline/puget-sound.json   # one scheduled run
python3 pipeline/check_updates.py --status                              # what is installed
python3 pipeline/check_updates.py --rollback                            # back to the prior release
```

`--store` names the release directory; the default is `web/public/charts`,
which [`publish_charts.py`](../pipeline/publish_charts.py) uploads. A run exits
non-zero when it needs a person: an incomplete catalog, a failed build, or a
withdrawn cell.

## One run

1. **Read the catalog.** A catalog that does not parse, or lists fewer than 90%
   of the cells the last complete one did, is incomplete. The run stops there
   and the release is not touched.
2. **Compare with the installed release.** The comparison is against the
   revisions the installed manifest was built from, not against the last run.
   Any number of missed runs is therefore one comparison, and a run after a
   failed one tries again.
3. **Flag what needs review.** A selected cell that is cancelled or no longer
   listed is a withdrawal. It blocks the build, since the selection has to
   change. Active cells of the selection's usage bands whose catalog footprint
   meets the region, and which are not selected, are listed as newly relevant
   once, the first time they appear. They do not block anything: adding a cell
   is a selection review, as the [update benchmark](update-benchmark.md) says.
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
| `last_attempt` | when the last run happened, its outcome, the changed cells, withdrawals, newly relevant cells and the archive delta |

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

- **Schedule.** [`.github/workflows/chart-updates.yml`](../.github/workflows/chart-updates.yml)
  runs daily and on demand, and only when the repository variable
  `CHARTS_URL` names the published charts. It fetches the published
  `manifest.json`, `releases.json` and `status.json`, runs `--release`, and
  keeps the store as a workflow artifact. It uploads with `publish_charts.py
  --upload` only when the variable `CHARTS_UPLOAD` is `true` and a Cloudflare
  token is set. NOAA posts most weekdays; a daily run costs one catalog download
  of about 10 MB when nothing changed.
- **Retention.** Two releases: the installed one and the one a rollback returns
  to (`--keep`). The store deletes older archives. Published archives are
  immutable and are not deleted from R2 by this workflow; removing them is a
  separate decision.

## Measured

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
