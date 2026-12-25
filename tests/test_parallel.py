# Arar — Geliştiren: ZORKAS A.Ş.
"""Pages read ahead in helper processes give the same results as one after the other."""
import os
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch
from local_dependencies import activate_local_dependencies
activate_local_dependencies()
from PIL import Image, ImageDraw, ImageFont
from arar import parallel
from arar.detection import analyze_page, list_pages
from arar.models import PageResult
from arar.parallel import PageReader
from tests.test_separator_split import poster


class PageReaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.source = Path(cls.temp.name)/'tarama.pdf'
        sheets = [poster('AYRAC', 9).resize((620, 877)) for _ in range(2)]   # separators in front
        for i in range(6):
            sheet = Image.new('RGB', (620, 877), 'white')
            ImageDraw.Draw(sheet).text((80, 300), f'Belge metni {i}', font=ImageFont.load_default(size=30), fill='black')
            sheets.append(sheet)
        sheets[0].save(cls.source, 'PDF', resolution=75, save_all=True, append_images=sheets[1:])

    @classmethod
    def tearDownClass(cls):
        parallel.shutdown()
        cls.temp.cleanup()

    def setUp(self):
        workers = patch('arar.parallel.worker_count', return_value=2)   # also on a small computer
        workers.start()
        self.addCleanup(workers.stop)
        self.cancel = threading.Event()

    def read(self, pages, start=0, analyze=analyze_page, **options):
        with PageReader(pages, analyze, self.cancel, start, **options) as reader:
            for i in range(start, len(pages)):
                reader.read(i)
            return reader.parallel

    def test_same_results_as_one_after_the_other(self):
        for options in ({}, dict(separator_barcode='AYRAC', split=True), dict(separator_barcode='AYRAC')):
            with self.subTest(options):
                expected, pages = list_pages(self.source), list_pages(self.source)
                with patch('arar.parallel.MIN_PAGES', 1000):
                    self.assertFalse(self.read(expected, **options))
                self.assertTrue(self.read(pages, **options))
                self.assertEqual(pages, expected)
        # The page after the leading separators is the first page of the PDF.
        pages = list_pages(self.source)
        self.read(pages, separator_barcode='AYRAC')
        self.assertEqual([p.state for p in pages], ['separator']*2+['review']+['attachment']*5)
        self.assertEqual([p.first_page_error for p in pages], [False]*2+[True]+[False]*5)

    def test_continuing_leaves_earlier_pages_and_decisions_alone(self):
        pages = list_pages(self.source)
        pages[5].decision = 'cover'
        self.read(pages, start=3)
        self.assertEqual([p.state for p in pages], ['pending']*3+['attachment']*5)
        self.assertEqual(pages[5].decision, 'cover')

    def test_a_failing_page_does_not_affect_the_others(self):
        pages = list_pages(self.source)[2:]
        pages.insert(3, PageResult(str(self.source), 99))
        with PageReader(pages, analyze_page, self.cancel) as reader:
            for i in range(len(pages)):
                if i == 3:
                    with self.assertRaises(Exception):
                        reader.read(i)
                else:
                    reader.read(i)
            self.assertTrue(reader.parallel)
        self.assertEqual([p.state for p in pages], ['attachment']*3+['pending']+['attachment']*3)

    def test_without_helpers_the_pages_are_read_in_this_process(self):
        with patch('arar.parallel._submit', side_effect=OSError('engellendi')):
            pages = list_pages(self.source)
            self.assertFalse(self.read(pages))
        self.assertNotIn('pending', [p.state for p in pages])
        # Helpers that crash in the middle.
        pages = list_pages(self.source)
        with PageReader(pages, analyze_page, self.cancel) as reader:
            for i in range(len(pages)):
                if i == 3:
                    parallel._pool.submit(os._exit, 1)
                    parallel._pool.submit(os._exit, 1)
                reader.read(i)
        self.assertNotIn('pending', [p.state for p in pages])
        self.assertTrue(self.read(list_pages(self.source)))     # the next analysis has new helpers

    def test_cancelling_leaves_the_page_unfinished(self):
        pages = list_pages(self.source)
        with PageReader(pages, analyze_page, self.cancel) as reader:
            reader.read(0)
            self.cancel.set()
            reader.read(1)
        self.assertEqual(pages[1].state, 'pending')

    def test_few_pages_and_other_functions_stay_in_this_process(self):
        with patch('arar.parallel._submit') as submit:
            self.assertFalse(self.read(list_pages(self.source)[:3]))
            seen = []
            self.read(list_pages(self.source), analyze=lambda page, cancel, first_page: seen.append(page.index))
            self.assertEqual(seen, list(range(8)))
            submit.assert_not_called()

    def test_helpers_are_offline(self):
        self.read(list_pages(self.source))
        with self.assertRaises(PermissionError):
            parallel._pool.submit(socket.create_connection, ('127.0.0.1', 9)).result(timeout=30)


if __name__ == '__main__':
    unittest.main()
