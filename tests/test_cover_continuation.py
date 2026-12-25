# Arar — Geliştiren: ZORKAS A.Ş.
"""Rule 6: a cover that does not fit on one page continues on the next page(s)."""
from pathlib import Path
import queue
import tempfile
import unittest
from unittest.mock import patch
from local_dependencies import activate_local_dependencies
activate_local_dependencies()
from pypdf import PdfReader, PdfWriter
from arar.models import (PageResult, Settings, apply_cover_continuation_rule, apply_duplicate_rule,
                         build_groups)
from arar.scanning import ScanStore, ScanWorker, approval_problem


def page(i, state='attachment', number='', stamp=None, source='a.pdf', decision=''):
    """A page as analysis leaves it; a Receiving Report page without a blue stamp waits for review."""
    if stamp is None:
        stamp = 'blue' if state == 'cover' else 'none'
    return PageResult(source, i, barcode=number, target_found=bool(number), stamp=stamp,
                      state=state, decision=decision)


def run_rules(pages, action='ask'):
    for i in range(len(pages)):
        apply_cover_continuation_rule(pages, i)
        apply_duplicate_rule(pages, i, action)
    return [p.effective_state for p in pages]


class CoverContinuationRuleTests(unittest.TestCase):
    def test_same_barcode_without_blue_stamp_right_after_the_cover_continues_it(self):
        for stamp in ('none', 'black', 'faint'):
            with self.subTest(stamp):
                pages = [page(0, 'cover', 'A'), page(1, 'review', 'A', stamp), page(2)]
                self.assertEqual(run_rules(pages), ['cover', 'cover_continued', 'attachment'])
                self.assertIn('kapağının devamı', pages[1].reason)
                groups, unassigned = build_groups(pages)
                self.assertEqual(([[p.index for p in g.pages] for g in groups], unassigned), ([[0, 1, 2]], []))
                self.assertEqual(approval_problem('review', pages), '')

    def test_a_cover_can_continue_over_several_pages(self):
        pages = [page(0, 'cover', 'A'), page(1, 'review', 'A'), page(2, 'attachment', 'A', 'black'),
                 page(3, 'review', 'A'), page(4)]
        self.assertEqual(run_rules(pages), ['cover'] + ['cover_continued']*3 + ['attachment'])
        self.assertEqual([p.index for p in build_groups(pages)[0][0].pages], [0, 1, 2, 3, 4])

    def test_it_must_follow_the_cover_directly(self):
        cases = {
            'after a following page': [page(0, 'cover', 'A'), page(1), page(2, 'review', 'A')],
            'another number': [page(0, 'cover', 'A'), page(1, 'review', 'B')],
            'after a page under review': [page(0, 'review', 'A', 'mixed'), page(1, 'review', 'A')],
            'in another PDF': [page(0, 'cover', 'A'), page(0, 'review', 'A', source='b.pdf')],
            'with a blue stamp (rule 7)': [page(0, 'cover', 'A'), page(1, 'cover', 'A')],
            'without a barcode': [page(0, 'cover', 'A'), page(1, 'review')],
        }
        for name, pages in cases.items():
            with self.subTest(name):
                run_rules(pages)
                self.assertNotIn('cover_continued', [p.state for p in pages])

    def test_separators_between_are_passed_over(self):
        pages = [page(0, 'cover', 'A'), page(1, 'separator'), page(2, 'review', 'A')]
        self.assertEqual(run_rules(pages), ['cover', 'separator', 'cover_continued'])
        self.assertEqual([p.index for p in build_groups(pages)[0][0].pages], [0, 2])

    def test_a_blue_stamped_repeat_after_the_continuation_is_still_a_cancelled_page(self):
        pages = [page(0, 'cover', 'A'), page(1, 'review', 'A'), page(2, 'cover', 'A'), page(3)]
        self.assertEqual(run_rules(pages, 'remove'), ['cover', 'cover_continued', 'cancelled', 'attachment'])
        self.assertEqual([p.index for p in build_groups(pages)[0][0].pages], [0, 1, 3])

    def test_continuation_keeps_adjacent_covers_sharing(self):
        pages = [page(0, 'cover', 'A'), page(1, 'review', 'A'), page(2, 'cover', 'B'), page(3)]
        run_rules(pages)
        shared, _ = build_groups(pages, 'shared')
        sequential, _ = build_groups(pages, 'sequential')
        self.assertEqual([[p.index for p in g.pages] for g in shared], [[0, 1, 3], [2, 3]])
        self.assertEqual([[p.index for p in g.pages] for g in sequential], [[0, 1], [2, 3]])

    def test_orphan_continuation_after_the_user_changes_the_cover_is_reported(self):
        pages = [page(0, 'cover', 'A'), page(1, 'review', 'A'), page(2)]
        run_rules(pages)
        pages[0].decision = 'attachment'
        groups, unassigned = build_groups(pages)
        self.assertEqual((groups, [p.index for p in unassigned]), ([], [0, 1, 2]))
        pages = [page(0, 'cover', 'B'), page(1), page(2, 'cover_continued', 'B')]
        groups, unassigned = build_groups(pages)
        self.assertEqual([p.index for p in unassigned], [2])
        self.assertIn('kapak devamı', approval_problem('review', pages))

    def test_user_can_mark_a_further_cover_page_without_a_barcode(self):
        pages = [page(0, 'cover', 'A'), page(1, 'review', decision='cover_continued'), page(2)]
        groups, unassigned = build_groups(pages)
        self.assertEqual(([[p.index for p in g.pages] for g in groups], unassigned), ([[0, 1, 2]], []))


class CoverContinuationScanTests(unittest.TestCase):
    def test_scan_with_a_two_page_cover_is_saved_without_review(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            incoming = root/'incoming'
            incoming.mkdir()
            settings = Settings(auto_watch=True, auto_save_scans=True, input_dirs=[str(incoming)],
                                archive_dir=str(root/'archive'))
            store = ScanStore(root/'queue')
            source = incoming/'scan.pdf'
            writer = PdfWriter()
            for _ in range(3):
                writer.add_blank_page(width=595, height=842)
            with source.open('wb') as handle:
                writer.write(handle)
            stat = source.stat()
            job_id = store.enqueue(source, 'Tarama_1', (stat.st_size, stat.st_mtime_ns), 'Fatura')

            def analyze(result, *args, **kwargs):
                # Page 2 repeats the cover's barcode without a stamp: on its own it needs review.
                if result.index < 2:
                    result.barcode, result.target_found = 'RR-1', True
                    result.stamp = 'blue' if result.index == 0 else 'none'
                    result.state = 'cover' if result.index == 0 else 'review'
                else:
                    result.state = 'attachment'
                return result
            with patch('arar.scanning.analyze_page', side_effect=analyze):
                ScanWorker(store, queue.Queue(), settings).analyze(store.get(job_id), settings)
            job = store.get(job_id)
            self.assertEqual(job['status'], 'done')
            saved = list(Path(job['archive']).glob('*.pdf'))
            self.assertEqual([path.name for path in saved], ['RR-1_Fatura.pdf'])
            self.assertEqual(len(PdfReader(saved[0]).pages), 3)


if __name__ == '__main__':
    unittest.main()
