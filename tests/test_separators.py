# Arar — Geliştiren: ZORKAS A.Ş.
"""Separator pages put between documents while scanning: analysis, grouping and saving."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from local_dependencies import activate_local_dependencies
activate_local_dependencies()
from arar.detection import analyze_page, list_pages
from arar.exporter import export_groups
from arar.models import DocumentGroup, PageResult, Settings, build_groups, opens_pdf
from tests.test_separator_split import save_pdf, sheet


class SeparatorAnalysisTests(unittest.TestCase):
    def test_separator_skips_other_checks_and_moves_the_first_page_check(self):
        with tempfile.TemporaryDirectory() as folder:
            pages = list_pages(save_pdf(Path(folder)/'scan.pdf', sheet('AYRAC-001'), sheet()))
            with patch('arar.detection.find_stamps') as stamps:
                pages[0] = first = analyze_page(pages[0], separator_barcode='AYRAC')
            stamps.assert_not_called()
            self.assertEqual(first.state, 'separator')
            self.assertFalse(first.first_page_error)
            self.assertEqual((first.barcode, first.stamp, first.evidence), ('', 'none', []))
            # The first page check applies to the page right after leading separators.
            self.assertTrue(opens_pdf(pages, 1))
            second = analyze_page(pages[1], separator_barcode='AYRAC', first_page=opens_pdf(pages, 1))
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
