# Arar — Geliştiren: ZORKAS A.Ş.
"""Separators recognised by their barcode, and documents split at them."""
from pathlib import Path
import queue
import tempfile
import unittest
from unittest.mock import patch
from local_dependencies import activate_local_dependencies
activate_local_dependencies()
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader
from arar.barcodes import CODE39_RAW, WIDTHS
from arar.detection import analyze_page, list_pages
from arar.exporter import export_groups
from arar.models import PageResult, Settings, build_groups, separator_match
from arar.scanning import ScanStore, ScanWorker, approval_problem, decode_pages, encode_pages


def bars(value, module=4):
    row = [False]*30
    for char in '*'+value+'*':
        for i, element in enumerate(CODE39_RAW[char]):
            row.extend([i % 2 == 0]*module*(3 if element.isupper() else 1))
        row.extend([False]*module)
    return Image.fromarray(np.where(np.tile(row+[False]*30, (90, 1)), 0, 255).astype('uint8'))


def poster(value, module, height=270, colour=(200, 118, 44), ink=(70, 42, 24)):
    """A sheet whose Code 128 barcode has an unusual size or shape."""
    symbols = [104]+[ord(char)-32 for char in value]
    symbols += [(104+sum(i*v for i, v in enumerate(symbols[1:], 1))) % 103, 106]
    image = Image.new('RGB', (1240, 1754), colour)
    draw = ImageDraw.Draw(image)
    x = 90
    for symbol in symbols:
        for i, width in enumerate(WIDTHS[symbol]):
            if i % 2 == 0:
                draw.rectangle((x, 700, x+int(width)*module-1, 700+height), fill=ink)
            x += int(width)*module
    assert x < 1200
    return image


def sheet(barcode='', text='', heading='', colour='white', turn=0):
    image = Image.new('RGB', (1240, 1754), colour)
    draw = ImageDraw.Draw(image)
    if heading:
        draw.text((130, 160), heading, font=ImageFont.load_default(size=30), fill='black')
    if barcode:
        image.paste(bars(barcode), (100, 205))
    if text:
        draw.text((130, 900), text, font=ImageFont.load_default(size=40), fill='black')
    return image.rotate(turn, expand=True)


def save_pdf(path, *images):
    images[0].save(path, 'PDF', resolution=150, save_all=True, append_images=list(images[1:]))
    return path


def report(value):
    return sheet(value, 'Rapor', 'RECEIVING REPORT NO')


SPLIT = dict(separator_barcode='AYRAC', split=True)


class SeparatorTextTests(unittest.TestCase):
    def test_text_inside_the_value_matches_in_any_letter_case(self):
        for setting in ('AYRAC', 'ayraç', ' Ayrac ', 'baska; ayrac', 'BASKA, AYRAC-001'):
            self.assertTrue(separator_match('AYRAC-001', setting), setting)
        for setting in ('', ' , ', 'AYRAC-002', 'RR'):
            self.assertFalse(separator_match('AYRAC-001', setting), setting)

    def test_settings_are_checked_saved_and_reloaded(self):
        with tempfile.TemporaryDirectory() as folder, patch('arar.models.ROOT', Path(folder)):
            loaded = Settings.load()
            self.assertEqual((loaded.separator_barcode, loaded.split_by_separator, loaded.split_text), ('', False, ''))
            for wrong in (dict(split_by_separator=True), dict(separator_barcode='AY'), dict(separator_barcode='AYRAC,1')):
                with self.subTest(wrong), self.assertRaises(ValueError):
                    Settings(**wrong).save()
            Settings(separator_barcode='AYRAC', split_by_separator=True).save()
            self.assertEqual(Settings.load().split_text, 'AYRAC')


class SeparatorBarcodeTests(unittest.TestCase):
    def analyze(self, image, **options):
        with tempfile.TemporaryDirectory() as folder:
            return analyze_page(list_pages(save_pdf(Path(folder)/'scan.pdf', image))[0], **options)

    def test_only_the_barcode_text_decides_whatever_else_is_on_the_page(self):
        orange = (236, 132, 52)
        for name, image in (('white', sheet('AYRAC-001')), ('with writing', sheet('AYRAC-001', 'Bu sayfada yazı var')),
                            ('coloured', sheet('AYRAC-002', colour=orange)), ('sideways', sheet('AYRAC-001', turn=90)),
                            ('upside down', sheet('AYRAC-001', turn=180))):
            with self.subTest(name):
                result = self.analyze(image, separator_barcode='AYRAC')
                self.assertEqual(result.state, 'separator')
                self.assertFalse(result.first_page_error)
        for name, image in (('coloured blank', sheet(colour=orange)), ('other barcode', sheet('URUN-55', colour=orange)),
                            ('printed text only', sheet(text='AYRAC-001'))):
            with self.subTest(name):
                self.assertNotEqual(self.analyze(image, separator_barcode='AYRAC').state, 'separator')

    def test_without_a_separator_text_no_page_is_a_separator(self):
        orange = (236, 132, 52)
        for name, image in (('coloured blank', sheet(colour=orange)), ('white blank', sheet()),
                            ('coloured with barcode', poster('SEPERATOR', 7)),
                            ('sideways', poster('SEPERATOR', 7).rotate(90, expand=True))):
            with self.subTest(name):
                self.assertNotEqual(self.analyze(image).state, 'separator')

    def test_barcode_printed_across_the_sheet_is_read(self):
        # Bars about 1 mm wide or more, on coloured paper, as on real separator sheets.
        for value, module in (('SEPERATOR', 7), ('AYRAC', 9), ('AYRAC', 12)):
            for turn in (0, 90, 180, 270):
                with self.subTest(value=value, module=module, turn=turn):
                    result = self.analyze(poster(value, module).rotate(turn, expand=True),
                                          separator_barcode=value, split=True)
                    self.assertEqual((result.state, result.other_barcodes), ('separator', [value]))
        # Bars much taller than the symbol is wide, and a wide symbol with short bars.
        for module, height in ((2, 270), (3, 800), (6, 800), (12, 60)):
            with self.subTest(module=module, height=height):
                result = self.analyze(poster('AYRAC', module, height), **SPLIT)
                self.assertEqual((result.state, result.other_barcodes), ('separator', ['AYRAC']))
        other = self.analyze(poster('URUN-5', 9), **SPLIT)
        self.assertEqual(other.state, 'attachment')

    def test_splitting_needs_no_cover_stamp_or_review(self):
        blank = self.analyze(sheet(text='Yazı'), **SPLIT)
        self.assertEqual((blank.state, blank.first_page_error, blank.split), ('attachment', False, 'AYRAC'))
        cover = self.analyze(report('RR-1001'), **SPLIT)
        self.assertEqual((cover.state, cover.number), ('attachment', 'RR-1001'))


def page(i, state='attachment', number='', source='a.pdf', decision='', split='AYRAC'):
    return PageResult(source, i, barcode=number, state=state, decision=decision, split=split)


class SplitGroupingTests(unittest.TestCase):
    def names(self, pages):
        groups, unassigned = build_groups(pages)
        self.assertEqual(unassigned, [])
        return [(g.number, [(p.source[0], p.index) for p in g.pages]) for g in groups]

    def test_pages_stay_together_in_order_across_pdfs_until_a_separator(self):
        pages = [page(0, 'separator'), page(1), page(2, number='A'), page(3, number='B'), page(0, source='b.pdf'),
                 page(1, 'separator', source='b.pdf'), page(2, 'separator', source='b.pdf'), page(3, source='b.pdf')]
        self.assertEqual(self.names(pages), [('A', [('a', 1), ('a', 2), ('a', 3), ('b', 0)]), ('Belge_002', [('b', 3)])])

    def test_manual_decisions_count(self):
        pages = [page(0, number='A'), page(1, number='B', decision='cover'), page(2, decision='separator'),
                 page(3, 'separator', decision='attachment'), page(4, decision='cancelled')]
        self.assertEqual(self.names(pages), [('B', [('a', 0), ('a', 1)]), ('Belge_002', [('a', 3)])])

    def test_unanalyzed_or_failed_pages_block_saving(self):
        for state in ('pending', 'review'):
            self.assertTrue(approval_problem('review', [page(0), page(1, state)]))
        self.assertTrue(approval_problem('review', [page(0, 'separator')]))
        self.assertEqual(approval_problem('review', [page(0), page(1, 'separator')]), '')

    def test_a_scan_keeps_the_way_it_was_analyzed(self):
        old = [page(0, 'cover', 'A', split=''), page(1, 'separator', split=''), page(2, split='')]
        self.assertEqual(self.names(old), [('A', [('a', 0), ('a', 2)])])
        self.assertEqual(decode_pages(encode_pages([page(0)]))[0].split, 'AYRAC')


class SplitEndToEndTests(unittest.TestCase):
    def test_two_pdfs_are_saved_as_the_documents_between_separators(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            first = save_pdf(folder/'1.pdf', report('RR-1001'), sheet(text='bir'), sheet('AYRAC-001'), sheet(text='iki'))
            second = save_pdf(folder/'2.pdf', sheet(text='üç'), sheet('AYRAC-002'), report('RR-1002'))
            pages = [analyze_page(p, **SPLIT) for source in (first, second) for p in list_pages(source)]
            groups, unassigned = build_groups(pages)
            self.assertEqual(unassigned, [])
            created = export_groups(groups, folder/'out')
            counts = {path.name: len(PdfReader(path).pages) for path in created if path.suffix == '.pdf'}
            self.assertEqual(counts, {'RR-1001.pdf': 2, 'Belge_002.pdf': 2, 'RR-1002.pdf': 1})

    def test_watched_scan_is_split_and_saved_automatically(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            source = save_pdf(folder/'scan.pdf', sheet(text='bir'), sheet('AYRAC-001'), report('RR-7'), report('RR-7'))
            store = ScanStore(folder/'queue')
            stat = source.stat()
            job_id = store.enqueue(source, 'Tarama_1', (stat.st_size, stat.st_mtime_ns), 'Fatura')
            settings = Settings(separator_barcode='AYRAC', split_by_separator=True, auto_save_scans=True,
                                archive_dir=str(folder/'archive'))
            worker = ScanWorker(store, queue.Queue(), settings)
            worker.analyze(store.get(job_id), settings)
            job = store.get(job_id)
            self.assertEqual(job['status'], 'done')
            self.assertEqual(sorted(p.name for p in Path(job['archive']).glob('*.pdf')),
                             ['Belge_001_Fatura.pdf', 'RR-7_Fatura.pdf'])


if __name__ == '__main__':
    unittest.main()
