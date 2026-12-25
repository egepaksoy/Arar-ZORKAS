# Arar — Geliştiren: ZORKAS A.Ş.
"""Rule 7: a second blue-stamped cover of the same Receiving Report is a cancelled page."""
from pathlib import Path
import queue
import tempfile
import unittest
from unittest.mock import patch
from local_dependencies import activate_local_dependencies
activate_local_dependencies()
from pypdf import PdfReader, PdfWriter
from arar.exporter import export_groups
from arar.models import DocumentGroup, PageResult, Settings, apply_duplicate_rule, build_groups
from arar.scanning import ScanStore, ScanWorker, approval_problem, decode_pages


def page(i, state='attachment', number='', source='a.pdf', decision='', manual=''):
    return PageResult(source, i, barcode=number, state=state, decision=decision, manual_barcode=manual,
                      target_found=bool(number), stamp='blue' if state == 'cover' else 'none')


def run_rule(pages, action):
    return [apply_duplicate_rule(pages, i, action) for i in range(len(pages))]


class DuplicateRuleTests(unittest.TestCase):
    def test_ask_leaves_the_second_cover_for_the_user(self):
        pages = [page(0, 'cover', 'A'), page(1, 'cover', 'A'), page(2)]
        self.assertEqual(run_rule(pages, 'ask'), [False, True, False])
        self.assertEqual([p.state for p in pages], ['cover', 'review', 'attachment'])
        self.assertTrue(pages[1].duplicate_cover)
        self.assertFalse(pages[0].duplicate_cover)
        self.assertIn('ID 1', pages[1].reason)
        self.assertIn('iptal sayfası', pages[1].reason)
        # Waiting for the decision keeps the document from being saved.
        problem = approval_problem('review', pages, reviewing=True)
        self.assertIn('ikinci kez kapak', problem)
        self.assertIn('ID 2', problem)

    def test_remove_and_keep_settle_the_page_automatically(self):
        for action, state, indexes in (('remove', 'cancelled', [0, 2]), ('keep', 'attachment', [0, 1, 2])):
            with self.subTest(action):
                pages = [page(0, 'cover', 'A'), page(1, 'cover', 'A'), page(2)]
                self.assertEqual(run_rule(pages, action), [False, False, False])
                self.assertEqual(pages[1].state, state)
                self.assertTrue(pages[1].duplicate_cover)
                groups, unassigned = build_groups(pages)
                self.assertEqual(unassigned, [])
                self.assertEqual([[p.index for p in g.pages] for g in groups], [indexes])
                self.assertEqual(approval_problem('review', pages), '')

    def test_later_duplicate_and_other_sources_are_found(self):
        pages = [page(0, 'cover', 'A'), page(1), page(2, 'cover', 'B'), page(3),
                 page(0, 'cover', 'A', source='b.pdf'), page(1, source='b.pdf')]
        run_rule(pages, 'remove')
        self.assertEqual([p.state for p in pages], ['cover', 'attachment', 'cover', 'attachment',
                                                     'cancelled', 'attachment'])
        groups, unassigned = build_groups(pages)
        self.assertEqual([g.number for g in groups], ['A', 'B'])
        # The page after the cancelled first page of b.pdf has no cover of its own.
        self.assertEqual([(p.source, p.index) for p in unassigned], [('b.pdf', 1)])

    def test_only_blue_stamped_covers_with_the_same_number_count(self):
        pages = [page(0, 'cover', 'A'), page(1, 'cover', 'B'), page(2, 'review', 'A'),
                 page(3, 'attachment', 'A'), page(4, 'cover', 'C', manual='A')]
        self.assertEqual(run_rule(pages, 'ask'), [False, False, False, False, True])
        self.assertEqual([p.duplicate_cover for p in pages], [False, False, False, False, True])

    def test_manual_decisions_are_respected(self):
        # The earlier cover was demoted by the user: the later page is the only cover.
        pages = [page(0, 'cover', 'A', decision='attachment'), page(1, 'cover', 'A')]
        self.assertEqual(run_rule(pages, 'ask'), [False, False])
        self.assertEqual(pages[1].state, 'cover')
        # A page already decided by the user needs no question.
        pages = [page(0, 'cover', 'A'), page(1, 'cover', 'A', decision='cancelled')]
        self.assertEqual(run_rule(pages, 'ask'), [False, False])
        self.assertEqual(pages[1].effective_state, 'cancelled')
        self.assertEqual(approval_problem('review', pages), '')

    def test_cancelled_page_between_covers_keeps_them_sharing(self):
        pages = [page(0, 'cover', 'A'), page(1, 'cancelled', 'A'), page(2, 'cover', 'B'), page(3)]
        groups, _ = build_groups(pages, 'shared')
        self.assertEqual([[p.index for p in g.pages] for g in groups], [[0, 3], [2, 3]])

    def test_exporter_refuses_cancelled_pages(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder)/'scan.pdf'
            writer = PdfWriter()
            for _ in range(2):
                writer.add_blank_page(width=595, height=842)
            with source.open('wb') as handle:
                writer.write(handle)
            pages = [PageResult(str(source), 0, barcode='A', state='cover'),
                     PageResult(str(source), 1, barcode='A', state='cancelled')]
            with self.assertRaisesRegex(ValueError, 'İptal'):
                export_groups([DocumentGroup('A', pages)], Path(folder)/'out')
            self.assertFalse(any((Path(folder)/'out').glob('*.pdf')))

    def test_setting_defaults_to_ask_survives_reload_and_rejects_unknown_values(self):
        with tempfile.TemporaryDirectory() as folder, patch('arar.models.ROOT', Path(folder)):
            self.assertEqual(Settings.load().duplicate_cover, 'ask')
            for value in ('remove', 'keep', 'ask'):
                Settings(duplicate_cover=value).save()
                self.assertEqual(Settings.load().duplicate_cover, value)
            with self.assertRaises(ValueError):
                Settings(duplicate_cover='delete').save()
            (Path(folder)/'.arar'/'settings.json').write_text('{"duplicate_cover": "x"}', encoding='utf-8')
            self.assertEqual(Settings.load().duplicate_cover, 'ask')


class DuplicateScanTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        incoming = root/'incoming'
        incoming.mkdir()
        self.settings = Settings(auto_watch=True, auto_save_scans=True, input_dirs=[str(incoming)],
                                 archive_dir=str(root/'archive'))
        self.store = ScanStore(root/'queue')
        source = incoming/'scan.pdf'
        writer = PdfWriter()
        for _ in range(3):
            writer.add_blank_page(width=595, height=842)
        with source.open('wb') as handle:
            writer.write(handle)
        stat = source.stat()
        self.job_id = self.store.enqueue(source, 'Tarama_1', (stat.st_size, stat.st_mtime_ns), 'Fatura')

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def analyze(result, *args, **kwargs):
        # Pages 1 and 2 are both blue-stamped covers of RR-1; page 3 follows.
        if result.index < 2:
            result.state, result.barcode, result.target_found, result.stamp = 'cover', 'RR-1', True, 'blue'
        else:
            result.state = 'attachment'
        return result

    def run_worker(self, action):
        self.settings.duplicate_cover = action
        with patch('arar.scanning.analyze_page', side_effect=self.analyze):
            ScanWorker(self.store, queue.Queue(), self.settings).analyze(self.store.get(self.job_id), self.settings)
        return self.store.get(self.job_id)

    def test_ask_keeps_the_scan_for_review(self):
        job = self.run_worker('ask')
        self.assertEqual(job['status'], 'review')
        pages = decode_pages(job['pages'])
        self.assertEqual([p.state for p in pages], ['cover', 'review', 'attachment'])
        self.assertTrue(pages[1].duplicate_cover)
        self.assertIn('ikinci kez kapak', approval_problem('review', pages))
        self.assertFalse(Path(self.settings.archive_dir).exists())

    def check_saved(self, action, count):
        job = self.run_worker(action)
        self.assertEqual(job['status'], 'done')
        saved = list(Path(job['archive']).glob('*.pdf'))
        self.assertEqual([path.name for path in saved], ['RR-1_Fatura.pdf'])
        self.assertEqual(len(PdfReader(saved[0]).pages), count)

    def test_automatic_remove_saves_without_the_cancelled_page(self):
        self.check_saved('remove', 2)

    def test_automatic_keep_saves_the_page_as_a_following_page(self):
        self.check_saved('keep', 3)


if __name__ == '__main__':
    unittest.main()
