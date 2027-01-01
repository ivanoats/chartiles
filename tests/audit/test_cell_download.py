"""A cell that does not match the catalog is fetched again, and never used."""
from contextlib import redirect_stdout
import io
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from urllib.parse import unquote
import zipfile

from pipeline import build

ADDRESS = 'https://www.charts.noaa.gov/ENCs/US3WA1EF.zip'


class CellDownload(unittest.TestCase):
    def fetch(self, updates, snapshot=None):
        """Serve one copy per request, each holding the update number given."""
        served, self.addresses = iter(updates), []

        def download(url, destination):
            self.addresses.append(url)
            update = next(served)
            with zipfile.ZipFile(destination, 'w') as archive:
                for number in range(update + 1):
                    archive.writestr(f'ENC_ROOT/US3WA1EF/US3WA1EF.{number:03}', str(number))

        def dataset(command, **_):
            # GDAL applies every update file beside the base cell.
            latest = len(list(Path(command[3]).parent.iterdir())) - 1
            return f'DSID_DSNM (String) = US3WA1EF.000\nDSID_EDTN (String) = 1\nDSID_UPDN (String) = {latest}\n'

        cell = {'name': 'US3WA1EF', 'edtn': '1', 'updn': '6'}
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(build, 'download', download), \
                mock.patch.object(build.subprocess, 'check_output', dataset), redirect_stdout(io.StringIO()):
            stage = Path(folder)
            if snapshot is not None:
                download(ADDRESS, stage / 'US3WA1EF.zip')
                self.addresses.clear()
                (stage / 'build').mkdir()
                snapshot, stage = stage, stage / 'build'
            source = build.fetch_current(stage, cell, snapshot, {})
            self.assertEqual(cell['sha256'], build.digest(stage / 'US3WA1EF.zip'))
            return source

    def test_a_current_copy_is_fetched_once_at_the_plain_address(self):
        self.fetch([6])
        self.assertEqual(self.addresses, [ADDRESS])

    def test_an_outdated_copy_is_fetched_again_at_another_spelling(self):
        self.fetch([5, 6])
        plain, retry = self.addresses
        self.assertEqual(plain, ADDRESS)
        self.assertNotEqual(retry, ADDRESS)
        self.assertEqual(unquote(retry), ADDRESS)

    def test_leftovers_of_a_rejected_copy_do_not_reach_the_next(self):
        self.fetch([7, 6])
        self.assertEqual(len(self.addresses), 2)

    def test_copies_that_never_match_stop_the_build(self):
        with self.assertRaisesRegex(build.RevisionMismatch, 'US3WA1EF: .*differs from catalog'):
            self.fetch([5] * build.DOWNLOAD_TRIES)
        self.assertEqual(len(self.addresses), build.DOWNLOAD_TRIES)

    def test_a_snapshot_is_not_fetched_again(self):
        with self.assertRaises(build.RevisionMismatch):
            self.fetch([5], snapshot=True)
        self.assertEqual(self.addresses, [])


if __name__ == '__main__':
    unittest.main()
