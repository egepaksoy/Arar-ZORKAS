# Arar — Geliştiren: ZORKAS A.Ş.
"""Coloured separator sheets put between documents while scanning."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from local_dependencies import activate_local_dependencies
activate_local_dependencies()
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from arar.detection import analyze_page, list_pages
from arar.exporter import export_groups
from arar.models import DocumentGroup, PageResult, Settings, build_groups, opens_pdf
from arar.separators import is_separator

DPI = 150
A4 = (1240, 1754)  # pixels at 150 dpi
ORANGE = (236, 132, 52)


def sheet(colour=ORANGE, *, bars=True, text='', digits=False, block=False):
    """A scanned sheet: paper colour, optional barcode bars, text or a dark picture."""
    image = Image.new('RGB', A4, colour)
    draw = ImageDraw.Draw(image)
    if bars:
        x = 250
        pattern = np.random.default_rng(7).integers(1, 5, 120)
        for i, width in enumerate(pattern):
            width = int(width)*3
            if x+width > 990:
                break
            if i % 2 == 0:
                draw.rectangle((x, 760, x+width-1, 1000), fill=(45, 30, 25))
            x += width
    if digits:
        draw.text((520, 1012), '0123456789', fill=(30, 30, 30), font=ImageFont.load_default(size=30))
    if text:
        draw.text((200, 1300), text, fill=(25, 25, 25), font=ImageFont.load_default(size=36))
    if block:
        draw.rectangle((300, 250, 700, 550), fill=(60, 40, 90))
    return image


def save_pdf(path, *images):
    images[0].save(path, 'PDF', resolution=DPI, save_all=True, append_images=list(images[1:]))
    return path


class SeparatorDetectionTests(unittest.TestCase):
    def check(self, image, expected):
        self.assertEqual(is_separator(np.asarray(image), DPI), expected)

    def test_coloured_sheets_without_writing_are_separators(self):
        for name, image in (
            ('orange with barcode', sheet()),
            ('orange blank', sheet(bars=False)),
            ('pale yellow with barcode', sheet((250, 238, 150))),
            ('green blank', sheet((120, 200, 130), bars=False)),
            ('barcode with digits under it', sheet(digits=True)),
            ('orange scanned in grayscale', sheet().convert('L').convert('RGB')),
        ):
            with self.subTest(name):
                self.check(image, True)

    def test_pages_with_writing_or_on_white_paper_are_not_separators(self):
        for name, image in (
            ('white blank', sheet((250, 250, 250), bars=False)),
            ('white with barcode', sheet((250, 250, 250))),
            ('orange with a text line', sheet(text='RECEIVING REPORT NO 12345')),
            ('orange with one word', sheet(bars=False, text='Fatura')),
            ('orange with a picture', sheet(block=True)),
            ('black page', sheet((20, 20, 20), bars=False)),
        ):
            with self.subTest(name):
                self.check(image, False)

    def test_scan_edges_and_specks_do_not_hide_a_separator(self):
        image = sheet()
        draw = ImageDraw.Draw(image)
        draw.rectangle((0, 0, A4[0], 40), fill=(0, 0, 0))           # scanner border
        draw.ellipse((30, 800, 75, 845), fill=(10, 10, 10))           # punch hole on dark backing
        for x, y in ((400, 400), (900, 1500)):
            draw.ellipse((x, y, x+3, y+3), fill=(40, 40, 40))         # dust
        self.check(image, True)

    def test_analysis_marks_separator_and_skips_other_checks(self):
        with tempfile.TemporaryDirectory() as folder:
            source = save_pdf(Path(folder)/'scan.pdf', sheet(), sheet((250, 250, 250), bars=False))
            pages = list_pages(source)
            with patch('arar.detection.find_report_barcodes') as barcodes, patch('arar.detection.find_stamps') as stamps:
                first = analyze_page(pages[0])
            barcodes.assert_not_called()
            stamps.assert_not_called()
            self.assertEqual(first.state, 'separator')
            self.assertFalse(first.first_page_error)
            self.assertEqual((first.barcode, first.stamp, first.evidence), ('', 'none', []))
            # The first page check applies to the page right after leading separators.
            pages[0] = first
            self.assertTrue(opens_pdf(pages, 1))
            second = analyze_page(pages[1], first_page=opens_pdf(pages, 1))
            self.assertTrue(second.first_page_error)
            self.assertEqual(second.state, 'review')


def page(i, state='attachment', number='', source='a.pdf', decision=''):
    return PageResult(source, i, barcode=number, state=state, decision=decision)


class SeparatorGroupingTests(unittest.TestCase):
    def test_separators_are_passed_over_and_never_grouped(self):
        pages = [page(0, 'separator'), page(1, 'cover', 'A'), page(2), page(3, 'separator'),
                 page(4), page(5, 'separator'), page(6, 'cover', 'B'), page(7)]
        groups, unassigned = build_groups(pages, 'sequential')
        self.assertEqual(unassigned, [])
        self.assertEqual([[p.index for p in g.pages] for g in groups], [[1, 2, 4], [6, 7]])

    def test_separator_between_adjacent_covers_keeps_them_sharing(self):
        pages = [page(0, 'cover', 'A'), page(1, 'separator'), page(2, 'cover', 'B'), page(3)]
        groups, _ = build_groups(pages, 'shared')
        self.assertEqual([[p.index for p in g.pages] for g in groups], [[0, 3], [2, 3]])

    def test_manual_decisions_override_detection_both_ways(self):
        pages = [page(0, 'cover', 'A'), page(1, 'separator', decision='attachment'), page(2, decision='separator')]
        groups, unassigned = build_groups(pages)
        self.assertEqual(unassigned, [])
        self.assertEqual([p.index for p in groups[0].pages], [0, 1])

    def test_first_page_skips_only_leading_separators(self):
        pages = [page(0, 'separator'), page(1, 'separator'), page(2), page(3)]
        self.assertEqual([opens_pdf(pages, i) for i in range(4)], [True, True, True, False])
        # A later page left alone after a partial save is not page 1 of its PDF.
        self.assertFalse(opens_pdf([page(5)], 0))
        self.assertFalse(opens_pdf([page(0, 'separator', source='b.pdf'), page(1)], 1))
        self.assertTrue(opens_pdf([page(0, 'separator'), page(1, 'separator', source='b.pdf'), page(0, source='b.pdf')], 2))

    def test_exporter_refuses_separator_pages(self):
        with tempfile.TemporaryDirectory() as folder:
            source = save_pdf(Path(folder)/'scan.pdf', sheet(), sheet())
            pages = list_pages(source)
            pages[0].state, pages[0].barcode = 'cover', 'A'
            pages[1].state = 'separator'
            with self.assertRaisesRegex(ValueError, 'Ayraç'):
                export_groups([DocumentGroup('A', pages)], Path(folder)/'out')
            self.assertFalse(any((Path(folder)/'out').glob('*.pdf')))

    def test_show_separators_setting_defaults_off_and_survives_reload(self):
        with tempfile.TemporaryDirectory() as folder, patch('arar.models.ROOT', Path(folder)):
            self.assertFalse(Settings.load().show_separators)
            Settings(show_separators=True).save()
            self.assertTrue(Settings.load().show_separators)


if __name__ == '__main__':
    unittest.main()
