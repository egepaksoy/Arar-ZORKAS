# Arar — Geliştiren: ZORKAS A.Ş.
"""Scan categories: names, settings, queue and saved records."""
from contextlib import closing
from pathlib import Path
import json
import os
import queue
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from local_dependencies import activate_local_dependencies
activate_local_dependencies()
from pypdf import PdfWriter
from arar.models import Settings, build_groups, check_categories
from arar.scanning import (FolderWatcher, ScanStore, ScanWorker, approval_problem, archive_approved, decode_pages,
                           encode_pages)


def analyzed(page, *args, **kwargs):
    page.state, page.barcode, page.stamp = 'cover', 'RR-1', 'blue'
    return page


class CategoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.input = self.folder/'in'
        self.input.mkdir()
        self.source = self.input/'scan.pdf'
        writer = PdfWriter()
        writer.add_blank_page(width=300, height=300)
        writer.write(self.source)
        self.store = ScanStore(self.folder/'queue')
        self.settings = Settings(auto_watch=True, input_dirs=[str(self.input)], archive_dir=str(self.folder/'archive'),
                                 input_categories={str(self.input): 'Kategori 2'})

    def watch(self, category=''):
        watcher = FolderWatcher(self.store, stable_seconds=0)
        watcher.poll(self.settings, 0, category=category)
        (job_id,), errors = watcher.poll(self.settings, 1, category=category)
        self.assertEqual(errors, [])
        return job_id

    def assert_saved(self, archive, category):
        pdf, = Path(archive).glob('*.pdf')
        marker = json.loads((Path(archive)/'Arar_onay.json').read_text(encoding='utf-8'))
        report = json.loads((Path(archive)/'Arar_islem_raporu.json').read_text(encoding='utf-8'))
        self.assertEqual((marker['kategori'], report['belgeler'][0]['kategori']), (category, category))
        self.assertEqual(pdf.name, f'RR-1_{category}.pdf')
        depth = len(Path(archive).relative_to(self.folder/'archive').parts)
        self.assertEqual(depth, 3)
        self.assertEqual(Path(archive).parent.name, category)

    def test_names_must_be_usable_as_folder_and_file_names(self):
        check_categories(['Fatura', 'Mal Kabul', 'İrsaliye & Sevk'])
        for wrong in ([], 'Fatura', [1], [''], [' '], ['A/B'], ['A:'], ['..'], ['Son.'], [' A'], ['CON'],
                      ['x'*41], ['Fatura', 'FATURA']):
            with self.subTest(wrong), self.assertRaises(ValueError):
                check_categories(wrong)

    def test_settings_are_saved_and_unusable_values_are_dropped(self):
        with patch('arar.models.ROOT', self.folder):
            self.settings.save()
            self.assertEqual(Settings.load().input_categories, {str(self.input): 'Kategori 2'})
            with self.assertRaises(ValueError):
                Settings(categories=[]).save()
            path = self.folder/'.arar/settings.json'
            data = json.loads(path.read_text(encoding='utf-8'))
            data['categories'] = ['Fatura']     # the folder's category is gone
            path.write_text(json.dumps(data), encoding='utf-8')
            self.assertEqual((Settings.load().categories, Settings.load().input_categories), (['Fatura'], {}))
            for wrong in ('x', [], ['A/B'], None):
                data['categories'] = wrong
                path.write_text(json.dumps(data), encoding='utf-8')
                self.assertEqual(Settings.load().categories, ['Kategori 1', 'Kategori 2', 'Kategori 3'])
                self.assertTrue(Settings.load().auto_watch)

    def test_scan_takes_the_category_of_its_input_folder(self):
        self.settings.auto_save_scans = True
        job_id = self.watch()
        self.assertEqual(self.store.get(job_id)['category'], 'Kategori 2')
        with patch('arar.scanning.analyze_page', side_effect=analyzed):
            ScanWorker(self.store, queue.Queue(), self.settings).analyze(self.store.get(job_id), self.settings)
        self.assertEqual(self.store.get(job_id)['status'], 'done')
        self.assert_saved(self.store.get(job_id)['archive'], 'Kategori 2')

    def test_category_chosen_for_incoming_scans_fills_in_for_folders_without_one(self):
        self.assertEqual(self.store.get(self.watch('Kategori 3'))['category'], 'Kategori 2')
        self.settings.input_categories = {}
        for number, category in enumerate(('Kategori 3', ''), 1):
            os.utime(self.source, ns=(1, number*10**18))     # the next scan reuses the file name
            self.assertEqual(self.store.get(self.watch(category))['category'], category)

    def test_scan_without_a_category_is_not_saved_until_it_gets_one(self):
        self.settings.auto_save_scans, self.settings.input_categories = True, {}
        job_id = self.watch()
        with patch('arar.scanning.analyze_page', side_effect=analyzed):
            ScanWorker(self.store, queue.Queue(), self.settings).analyze(self.store.get(job_id), self.settings)
        job = self.store.get(job_id)
        self.assertEqual(job['status'], 'review')
        pages = decode_pages(job['pages'])
        self.assertIn('Kategori', approval_problem('review', pages, category=''))
        self.assertEqual(approval_problem('review', pages, category='Kategori 3'), '')
        with self.assertRaises(ValueError):
            archive_approved(self.store, job, build_groups(pages)[0], self.settings.archive_dir)
        self.assertEqual(self.store.get(job_id)['status'], 'review')
        self.assertFalse((self.folder/'archive').exists())

        self.assertEqual(self.store.set_category([job_id], 'Kategori 3'), [job_id])
        archive_approved(self.store, self.store.get(job_id), build_groups(pages)[0], self.settings.archive_dir)
        self.assert_saved(self.store.get(job_id)['archive'], 'Kategori 3')
        self.assertEqual(self.store.set_category([job_id], 'Kategori 1'), [])     # already saved

    def test_category_changed_during_analysis_is_the_one_saved(self):
        self.settings.auto_save_scans = True
        job_id = self.watch()
        def analyze(page, *args, **kwargs):
            self.store.set_category([job_id], 'Kategori 1')
            return analyzed(page)
        with patch('arar.scanning.analyze_page', side_effect=analyze):
            ScanWorker(self.store, queue.Queue(), self.settings).analyze(self.store.get(job_id), self.settings)
        self.assert_saved(self.store.get(job_id)['archive'], 'Kategori 1')

    def test_queue_from_an_older_version_is_kept(self):
        job_id = self.watch()
        with closing(sqlite3.connect(self.store.database)) as db:
            db.execute('ALTER TABLE jobs DROP COLUMN category')
            db.commit()
        job, = ScanStore(self.folder/'queue').jobs(pending_only=True, include_pages=False)
        self.assertEqual((job['id'], job['category']), (job_id, ''))


if __name__ == '__main__':
    unittest.main()
