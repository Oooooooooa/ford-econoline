import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile


CLI = Path(__file__).resolve().parents[1] / "tools" / "manuals.py"
SECTION = "Brakes/Diagnosis/Brake%20Pads/"


class ManualIndexTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.database = self.root / "manuals.sqlite"
        self.toc = self.root / "toc.html"
        self.toc.write_text(
            '<div class="main">'
            f'<a href="{SECTION}">Brake Pads</a>'
            '<a href="Powertrain/P0302/">P0302</a>'
            '<a href="/Ford/2014/">2014</a>'
            '<a href="../Repair%20and%20Diagnosis/">Split view</a>'
            '</div>',
            encoding="utf-8",
        )

    def run_cli(self, *args, check=True):
        return subprocess.run(
            [sys.executable, CLI, "--db", self.database, *args],
            check=check, capture_output=True, text=True,
        )

    def test_toc_indexes_links_and_merges_matching_trim_results(self):
        counts = json.loads(self.run_cli("build", "--toc", "XL", self.toc,
                                         "--toc", "XLT", self.toc).stdout)
        self.assertEqual(counts["sections"], 2)
        result, = json.loads(self.run_cli("search", "brake pads").stdout)
        self.assertEqual(set(result["sources"]), {"XL", "XLT"})
        self.assertTrue(result["sources"]["XL"].endswith(SECTION))
        self.assertEqual(json.loads(self.run_cli("search", "split view").stdout), [])
        self.assertEqual(len(json.loads(self.run_cli("search", "P0302").stdout)), 1)

    def test_archive_indexes_body_and_bad_rebuild_preserves_database(self):
        archive = self.root / "manual.zip"
        with ZipFile(archive, "w") as document:
            document.writestr(
                "Ford/2014/Vehicle/Repair and Diagnosis/Brakes/Diagnosis/Brake Pads/index.html",
                '<div class="main"><h1>Brake Pads</h1><p>Measure lining thickness.</p>'
                '<script>unrelatedScript</script></div>',
            )
        counts = json.loads(self.run_cli("build", "--archive", "XL", archive).stdout)
        self.assertEqual(counts["full_text_sections"], 1)
        result, = json.loads(self.run_cli("search", "lining thickness").stdout)
        self.assertIn("XL", result["full_text"])
        self.assertEqual(json.loads(self.run_cli("search", "unrelatedScript").stdout), [])
        self.assertNotEqual(self.run_cli("build", "--archive", "XL", self.toc, check=False).returncode, 0)
        self.assertEqual(len(json.loads(self.run_cli("search", "lining thickness").stdout)), 1)

    def test_lemon_numbered_pages_match_live_outline_links(self):
        # LEMON keeps repeated and trailing spaces in section URLs.
        unusual_section = "Brakes/Diagnosis/Brake%20%20Pads%20/"
        self.toc.write_text(self.toc.read_text(encoding="utf-8").replace(SECTION, unusual_section),
                            encoding="utf-8")
        archive = self.root / "lemon.zip"
        with ZipFile(archive, "w") as document:
            document.writestr(
                "2014 Ford E-350/index.html",
                '<div class="main"><a href="pages/12.html">Repair and Diagnosis, '
                'all links on one page</a><a href="pages/8.html">Labor Times</a></div>',
            )
            document.writestr("2014 Ford E-350/pages/1.html", '<div class="main">Vehicle</div>')
            document.writestr("2014 Ford E-350/pages/8.html", '<div class="main">Labor hours</div>')
            document.writestr(
                "2014 Ford E-350/pages/12.html",
                '<div class="main"><a href="../pages/26.html">Brake Pads</a></div>',
            )
            document.writestr(
                "2014 Ford E-350/pages/26.html",
                '<div class="header">'
                '<a class="breadcrumb-part" href="../pages/12.html">Repair and Diagnosis (Single Page)</a>'
                '<a class="breadcrumb-part" href="../pages/12.html#Brakes/">Brakes</a>'
                '<a class="breadcrumb-part" href="../pages/12.html#Brakes/Diagnosis/">Diagnosis</a>'
                '<a class="breadcrumb-part" href="../pages/26.html">Brake  Pads </a></div>'
                '<div class="main"><h1>Brake Pads</h1><p>Measure lining thickness.</p></div>',
            )
        counts = json.loads(self.run_cli("build", "--toc", "XL", self.toc,
                                         "--toc", "XLT", self.toc,
                                         "--archive", "XL", archive).stdout)
        self.assertEqual(counts["sections"], 2)
        self.assertEqual(counts["full_text_sections"], 1)
        result, = json.loads(self.run_cli("search", "lining thickness").stdout)
        self.assertTrue(result["sources"]["XL"].endswith(unusual_section))
        self.assertIn("XL", result["full_text"])
        self.assertEqual(json.loads(self.run_cli("search", "labor hours").stdout), [])
