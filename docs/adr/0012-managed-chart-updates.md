# 0012. Keep the last good chart release through a scheduled update

Date: 2026-12-15

## Status

Proposed

## Context

I tried the update check with the same NOAA revisions we used for the
120-cell Puget Sound release. It wanted to rebuild. The job had picked up
our older 99-cell selection. We could have lost 21 cells on a day when
NOAA hadn't changed a thing.

There's a second difference between my Mac and a GitHub Actions runner.
I have the previous charts on disk. The runner starts empty. Our first
managed update has to work with what we already have in R2, including a
raster chart that has its own publication date.

## Decision

Run the check daily in GitHub Actions. Compare the region, bounds and
ordered cell list with the published manifest before building. Stop for
review if they differ. Changing the area we cover is a separate decision.

Start once from the existing manifest. From then on, read the release
history and check status through the same Worker that serves the charts.
Stop if those records are unavailable or disagree. Save the check time and
the cells we've already flagged even on days when the chart stays the same.

Keep the current release and one previous release in the managed history
until the next replacement. Verify the previous vector archive and the
attached raster on a fresh runner before switching releases. Publish the
manifest last. Leave the immutable archives in R2.

## Consequences

One step back lets us undo the update we just made. Keeping a longer local
history would mean carrying more archives through each run. We can revisit
that if we need to go back several revisions. Removing older objects from
R2 needs a separate decision because someone may still have a manifest
that refers to them.

The [runbook](../managed-updates.md) covers the first run, dry runs and
rollback. If publication stops between writes, compare the records with
the manifest before resuming. R2 updates these files individually.
