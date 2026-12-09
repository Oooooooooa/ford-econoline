from importlib.util import find_spec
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

    def test_bulletin_search_finds_ford_number_and_symptoms_with_nhtsa_link(self):
        catalog = self.root / "bulletins.csv"
        report_url = "https://static.nhtsa.gov/odi/tsbs/2016/MC-10204997-9999.pdf"
        catalog.write_text(
            "nhtsa_id,document_id,issuer,date,models,component,summary,note,pdf\n"
            f"10204997,16-0032,Ford,2016-03-01,E-350,Power train,"
            f"4R75E gear slippage and whining,P0733,{report_url}\n",
            encoding="utf-8",
        )
        counts = json.loads(self.run_cli("build", "--toc", "XLT", self.toc,
                                         "--bulletins", catalog).stdout)
        self.assertEqual(counts["bulletins"], 1)
        for query in ("16-0032", "4R75E slippage", "P0733", "10204997"):
            result, = json.loads(self.run_cli("search", query, "--bulletins").stdout)
            self.assertEqual(result["nhtsa_id"], "10204997")
            self.assertEqual(result["sources"]["bulletins"], report_url)
        self.assertEqual(json.loads(self.run_cli("search", "P0733", "--trim", "XLT").stdout), [])
        self.assertEqual(json.loads(self.run_cli("search", "brake pads", "--bulletins").stdout), [])

    @unittest.skipUnless(find_spec("pypdfium2") and find_spec("reportlab"), "PDF test dependencies unavailable")
    def test_owner_pdf_search_keeps_workshop_index_and_links_to_physical_page(self):
        from reportlab.pdfgen.canvas import Canvas

        filename = self.root / "owner.pdf"
        pdf = Canvas(str(filename))
        pdf.drawString(72, 720, "2014 E-SERIES Owner's Manual")
        pdf.showPage()
        pdf.bookmarkPage("specifications")
        pdf.addOutlineEntry("Capacities and Specifications", "specifications")
        pdf.drawString(72, 720, "Engine oil: 5.7 L with filter.")
        pdf.save()

        counts = json.loads(self.run_cli("build", "--toc", "XLT", self.toc,
                                         "--owner", filename).stdout)
        self.assertEqual(counts["owner_pages"], 2)
        self.assertEqual(counts["sections"], 2)
        result, = json.loads(self.run_cli("search", "engine oil", "--owner").stdout)
        self.assertEqual(result["title"], "Capacities and Specifications")
        self.assertEqual(result["pdf_page"], 2)
        self.assertTrue(result["sources"]["owner"].endswith("#page=2"))
        self.assertIn("5.7 L", result["full_text"]["owner"])
        self.assertEqual(len(json.loads(self.run_cli("search", "P0302", "--trim", "XLT").stdout)), 1)
        self.assertEqual(json.loads(self.run_cli("search", "engine oil", "--trim", "XLT").stdout), [])
