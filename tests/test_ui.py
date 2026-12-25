# Arar — Geliştiren: ZORKAS A.Ş.
"""Optional desktop integration checks; enable with ARAR_UI_TESTS=1."""
import os
import gc
import tempfile
import threading
import time
import tkinter as tk
import unittest
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch
from local_dependencies import activate_local_dependencies
activate_local_dependencies()
from pypdf import PdfWriter
from arar.app import AMBER, ArarApp
from arar.models import PageResult, Settings, build_groups
from arar.scanning import ScanStore, encode_pages


@unittest.skipUnless(os.environ.get('ARAR_UI_TESTS')=='1','Masaüstü testi için ARAR_UI_TESTS=1 ayarlayın.')
class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Tk objects must be collected on this thread, including closed dialogs.
        # Automatic cyclic GC can otherwise run inside a PDF preview worker.
        cls.gc_was_enabled=gc.isenabled()
        gc.disable()

    @classmethod
    def tearDownClass(cls):
        gc.collect()
        if cls.gc_was_enabled:
            gc.enable()

    def setUp(self):
        # Collect closed Tk fixtures on the UI thread, before starting workers.
        gc.collect()
        self.existing_threads=set(threading.enumerate())
        self.temp=tempfile.TemporaryDirectory()
        self.source=Path(self.temp.name)/'pages.pdf'
        writer=PdfWriter()
        writer.add_blank_page(width=595,height=842)
        writer.add_blank_page(width=595,height=842)
        with self.source.open('wb') as handle:
            writer.write(handle)
        self.root=tk.Tk()
        with patch('arar.app.Settings.load',return_value=Settings(notify_analysis_done=False)), \
                patch('arar.app.ScanStore',return_value=ScanStore(Path(self.temp.name)/'queue')):
            self.app=ArarApp(self.root)
        self.app.pages=[PageResult(str(self.source),i) for i in range(2)]
        self.app.sources=[str(self.source)]
        self.app.manual_category='Kategori 1'
        self.app._show_category()
        self.app._refresh()
        self.root.update()
        self.gate=threading.Event()

    def tearDown(self):
        self.app.cancel.set()
        self.app.resume.set()
        self.gate.set()
        self.pump_until(lambda:not self.app.busy)
        self.app.close()
        for worker in set(threading.enumerate())-self.existing_threads:
            worker.join(timeout=10)
            self.assertFalse(worker.is_alive(),'Testin PDF işçisi zamanında kapanmadı.')
        # A preview already rendering when the window closes can briefly hold
        # the fixture PDF open on Windows. Wait for that worker to release it.
        deadline=time.monotonic()+5
        while True:
            try:
                self.temp.cleanup()
                break
            except PermissionError:
                if time.monotonic()>=deadline:
                    raise
                time.sleep(.02)
        self.app=None
        self.root=None
        gc.collect()

    def descendants(self,parent):
        result=[]
        for child in parent.winfo_children():
            result.append(child)
            result.extend(self.descendants(child))
        return result

    def pump_until(self,condition,timeout=10):
        deadline=time.monotonic()+timeout
        while not condition() and time.monotonic()<deadline:
            self.root.update()
            time.sleep(.01)
        self.root.update()
        self.assertTrue(condition(),'Arayüz işlemi zamanında tamamlanmadı.')

    def test_stamp_thresholds_are_saved_and_invalid_values_are_rejected(self):
        with patch('arar.models.ROOT',Path(self.temp.name)):
            self.app.show_settings()
            self.root.update()
            dialog=next(widget for widget in self.root.winfo_children() if isinstance(widget,tk.Toplevel))
            inputs=[child for child in self.descendants(dialog) if child.winfo_class()=='TSpinbox']
            self.assertEqual([field.get() for field in inputs],['85','74'])
            save=next(widget for widget in self.descendants(dialog) if widget.winfo_class()=='TButton' and widget.cget('text')=='Ayarları kaydet')
            inputs[0].set('0')
            with patch('arar.app.messagebox.showerror') as error:
                save.invoke()
                error.assert_called_once()
            self.assertTrue(dialog.winfo_exists())
            self.assertEqual(self.app.settings.stamp_threshold,85)
            inputs[0].set('78')
            inputs[1].set('68')
            save.invoke()
            self.root.update()
            loaded=Settings.load()
            self.assertEqual((loaded.stamp_threshold,loaded.scan_stamp_threshold),(78,68))

    def test_scan_settings_are_saved_and_fit_in_dialog(self):
        folders=[Path(self.temp.name)/f'input{index}' for index in range(1,4)]
        archive=Path(self.temp.name)/'archive'
        for folder in (*folders,archive):
            folder.mkdir()
        with patch('arar.models.ROOT',Path(self.temp.name)):
            self.app.show_settings()
            self.root.update()
            dialog=next(widget for widget in self.root.winfo_children() if isinstance(widget,tk.Toplevel))
            tabs=next(widget for widget in dialog.winfo_children() if widget.winfo_class()=='TNotebook')
            tabs.select(4)
            self.root.update()
            scanning=dialog.nametowidget(tabs.tabs()[4])
            option=next(widget for widget in self.descendants(scanning) if widget.winfo_class()=='TCheckbutton')
            self.assertFalse(option.instate(['selected']))
            option.invoke()
            auto_save=next(widget for widget in self.descendants(scanning) if widget.winfo_class()=='TCheckbutton'
                           and widget.cget('text')=='İnceleme gerekmeyen otomatik taramaları kaydet')
            self.assertFalse(auto_save.instate(['selected']))
            auto_save.invoke()
            add=next(widget for widget in self.descendants(scanning) if widget.winfo_class()=='TButton'
                     and widget.cget('text')=='Klasör ekle')
            choose=next(widget for widget in self.descendants(scanning) if widget.winfo_class()=='TButton'
                        and widget.cget('text')=='Seç')
            with patch('arar.app.filedialog.askdirectory',side_effect=[str(folder) for folder in (*folders,archive)]):
                for _ in folders:
                    add.invoke()
                choose.invoke()
            for widget in scanning.winfo_children():
                self.assertLessEqual(widget.winfo_y()+widget.winfo_reqheight(),scanning.winfo_height())
            save=next(widget for widget in self.descendants(dialog) if widget.winfo_class()=='TButton'
                      and widget.cget('text')=='Ayarları kaydet')
            save.invoke()
            self.root.update()
            loaded=Settings.load()
            self.assertTrue(loaded.auto_watch)
            self.assertTrue(loaded.auto_save_scans)
            self.assertEqual(loaded.input_dirs,[str(folder) for folder in folders])
            self.assertEqual(loaded.archive_dir,str(archive))
            self.app.settings.auto_watch=False

    def _queued_scan(self,name='scan.pdf'):
        source=Path(self.temp.name)/name
        source.write_bytes(self.source.read_bytes())
        stat=source.stat()
        job_id=self.app.scan_store.enqueue(source,'Tarama_1',(stat.st_size,stat.st_mtime_ns),'Kategori 1')
        job=next(job for job in self.app.scan_store.jobs() if job['id']==job_id)
        from arar.scanning import decode_pages
        pages=decode_pages(job['pages'])
        pages[0].state='cover'
        pages[0].barcode='REPORT'
        pages[1].state='attachment'
        self.app.scan_store.update(job_id,status='review',pages=encode_pages(pages))
        return job_id

    def test_input_folder_list_can_be_edited_removed_and_renumbered(self):
        folders=[Path(self.temp.name)/f'folder{i}' for i in range(4)]
        for folder in folders:
            folder.mkdir()
        self.app.settings.input_dirs=[str(folder) for folder in folders[:3]]
        with patch('arar.models.ROOT',Path(self.temp.name)):
            self.app.show_settings()
            self.root.update()
            dialog=next(widget for widget in self.root.winfo_children() if isinstance(widget,tk.Toplevel))
            tabs=next(widget for widget in dialog.winfo_children() if widget.winfo_class()=='TNotebook')
            scanning=dialog.nametowidget(tabs.tabs()[4])
            tree=next(widget for widget in self.descendants(scanning) if widget.winfo_class()=='Treeview')
            def button(text):
                return next(widget for widget in self.descendants(dialog) if widget.winfo_class()=='TButton'
                            and widget.cget('text')==text)
            tree.selection_set('1')
            button('Seçileni kaldır').invoke()
            self.assertEqual([tree.item(item,'values')[0] for item in tree.get_children()],['1.','2.'])
            tree.selection_set('1')
            with patch('arar.app.filedialog.askdirectory',return_value=str(folders[3])):
                button('Değiştir').invoke()
            with patch('arar.app.filedialog.askdirectory',return_value=str(folders[0])), \
                    patch('arar.app.messagebox.showerror') as error:
                button('Klasör ekle').invoke()
            error.assert_called_once()
            self.assertEqual(len(tree.get_children()),2)
            button('Ayarları kaydet').invoke()
            self.root.update()
            self.assertEqual(Settings.load().input_dirs,[str(folders[0]),str(folders[3])])

    def test_watch_tick_survives_foreign_grab_and_waits_for_it(self):
        job_id=self._queued_scan()
        self.app.clear_files()
        self.app._refresh_scan_queue()
        self.app.scan_auto_open=True
        popup=tk.Toplevel(self.root)
        popup.grab_set()
        try:
            self.app._scan_tick()
            self.assertEqual(self.app.watch_error,'')
            self.assertIsNone(self.app.scan_job_id)  # Waits for the grab to end.
        finally:
            popup.grab_release()
            popup.destroy()
        self.app._scan_tick()
        self.assertEqual(self.app.scan_job_id,job_id)

    def test_scan_table_shows_progress_and_keeps_selection_across_refresh(self):
        first=self._queued_scan()
        second=self._queued_scan('second.pdf')
        self.app.scan_store.update(second,status='analyzing')
        self.app.clear_files()
        self.app.events.put(('scan_progress',second,3,11))
        self.pump_until(lambda:self.app.events.empty())
        tree=self.app.scan_tree
        self.assertEqual(list(tree.get_children()),[first,second])
        values=tree.set(second)
        self.assertEqual(values['state'],'Analiz ediliyor')
        self.assertIn('3/11',values['progress'])
        self.assertEqual(tree.set(first,'state'),'Onay bekliyor')
        tree.selection_set(second)
        self.app._refresh_scan_queue()
        self.assertEqual(tree.selection(),(second,))
        self.assertFalse(self.app.scan_empty.winfo_ismapped())
        self.app.scan_clear_btn.invoke()
        self.assertEqual(tree.get_children(),())
        self.app.root.update()
        self.assertTrue(self.app.scan_empty.winfo_ismapped())

    def test_open_scan_explains_why_an_analyzing_scan_cannot_open(self):
        job_id=self._queued_scan()
        self.app.scan_store.update(job_id,status='analyzing')
        self.app.clear_files()
        self.app.events.put(('scan_progress',job_id,3,11))
        self.pump_until(lambda:self.app.events.empty())
        with patch('arar.app.messagebox.showinfo') as info:
            self.app.open_scan()
        info.assert_called_once()
        self.assertIn('3/11',info.call_args.args[1])
        self.assertIsNone(self.app.scan_job_id)

    def test_double_click_on_ready_scan_opens_it(self):
        job_id=self._queued_scan()
        self.app.clear_files()
        self.app._refresh_scan_queue()
        tree=self.app.scan_tree
        self.root.update()
        x,y,width,height=tree.bbox(job_id)
        for _ in range(2):  # Two quick clicks make Tk report a double click.
            for event in ('<ButtonPress-1>','<ButtonRelease-1>'):
                tree.event_generate(event,x=x+10,y=y+height//2)
        self.root.update()
        self.assertEqual(self.app.scan_job_id,job_id)

    def test_enter_on_ready_scan_opens_it(self):
        job_id=self._queued_scan()
        self.app.clear_files()
        self.app._refresh_scan_queue()
        self.app.scan_tree.focus_force()
        self.app.scan_tree.event_generate('<Return>')
        self.root.update()
        self.assertEqual(self.app.scan_job_id,job_id)

    def _needs_decision_scan(self,name):
        job_id=self._queued_scan(name)
        from arar.scanning import decode_pages
        pages=decode_pages(self.app.scan_store.get(job_id)['pages'])
        pages[1].state='review'
        self.app.scan_store.update(job_id,pages=encode_pages(pages))
        return job_id

    def test_selected_scans_are_approved_together_and_unready_ones_are_skipped(self):
        first=self._queued_scan('a.pdf')
        second=self._queued_scan('b.pdf')
        blocked=self._needs_decision_scan('c.pdf')
        self.app.clear_files()
        self.app._refresh_scan_queue()
        archive=Path(self.temp.name)/'archive'
        self.app.settings.archive_dir=str(archive)
        self.app.scan_tree.selection_set([first,second,blocked])
        with patch('arar.app.messagebox.askyesno',return_value=True) as ask, \
                patch('arar.app.messagebox.showinfo') as info,patch('arar.app.messagebox.showwarning') as warning:
            self.app.scan_approve_btn.invoke()
            self.assertTrue(self.app.busy)
            self.pump_until(lambda:not self.app.busy)
        self.assertIn('2 tarama',ask.call_args.args[1])
        self.assertIn('c.pdf',ask.call_args.args[1])
        warning.assert_not_called()
        info.assert_called_once()
        store=self.app.scan_store
        self.assertEqual([store.get(job)['status'] for job in (first,second,blocked)],['done','done','review'])
        for job in (first,second):
            folder=Path(store.get(job)['archive'])
            self.assertTrue((folder/'REPORT_Kategori 1.pdf').is_file())
            self.assertTrue((folder/'Arar_onay.json').is_file())
        self.assertEqual(self.app.scan_ids,[blocked])
        self.assertTrue(Path(store.get(first)['original']).is_file())

    def test_batch_approval_of_the_open_scan_closes_it(self):
        first=self._queued_scan('a.pdf')
        second=self._queued_scan('b.pdf')
        self.app.clear_files()
        self.app._refresh_scan_queue()
        self.app.scan_tree.selection_set(first)
        self.app.open_scan()
        self.app.settings.archive_dir=str(Path(self.temp.name)/'archive')
        self.app.scan_tree.selection_set([first,second])
        with patch('arar.app.messagebox.askyesno',return_value=True),patch('arar.app.messagebox.showinfo'):
            self.app.scan_approve_btn.invoke()
            self.pump_until(lambda:not self.app.busy)
        self.assertIsNone(self.app.scan_job_id)
        self.assertEqual(self.app.pages,[])
        self.assertEqual(self.app.scan_ids,[])

    def test_batch_approval_declined_or_empty_changes_nothing(self):
        first=self._queued_scan('a.pdf')
        self.app.clear_files()
        self.app._refresh_scan_queue()
        self.app.settings.archive_dir=str(Path(self.temp.name)/'archive')
        with patch('arar.app.messagebox.askyesno',return_value=False) as ask:
            self.app.scan_tree.selection_set(first)
            self.app.scan_approve_btn.invoke()
        ask.assert_called_once()
        self.assertEqual(self.app.scan_store.get(first)['status'],'review')
        self.assertFalse(self.app.busy)
        with patch('arar.app.messagebox.showinfo') as info:
            self.app.scan_tree.selection_set(())
            self.app.scan_approve_btn.invoke()
        info.assert_called_once()
        self.assertEqual(self.app.scan_store.get(first)['status'],'review')

    def test_inspecting_with_several_scans_selected_asks_for_a_single_one(self):
        first=self._queued_scan('a.pdf')
        second=self._queued_scan('b.pdf')
        self.app.clear_files()
        self.app._refresh_scan_queue()
        self.app.scan_tree.selection_set([first,second])
        with patch('arar.app.messagebox.showinfo') as info:
            self.app.open_scan()
        info.assert_called_once()
        self.assertIsNone(self.app.scan_job_id)

    def test_scan_section_collapses_on_header_click_and_restores(self):
        self._queued_scan()
        self.app.clear_files()
        self.app._refresh_scan_queue()
        self.root.update()
        self.assertTrue(self.app.scan_body.winfo_ismapped())
        before=self.app.scan_tree.winfo_height()
        self.app.scan_arrow.event_generate('<Button-1>')
        self.root.update()
        self.assertFalse(self.app.scan_body.winfo_ismapped())
        self.assertEqual(self.app.scan_arrow.cget('text'),'▸')
        self.assertIn('1 işlem',self.app.scan_summary.cget('text'))  # Summary stays visible.
        self.app.scan_arrow.event_generate('<Button-1>')
        self.root.update()
        self.assertTrue(self.app.scan_body.winfo_ismapped())
        self.assertEqual(self.app.scan_arrow.cget('text'),'▾')
        self.assertEqual(self.app.scan_tree.winfo_height(),before)

    def test_scan_table_and_note_say_why_a_scan_cannot_be_saved(self):
        ready=self._queued_scan('a.pdf')
        blocked=self._needs_decision_scan('b.pdf')
        busy=self._queued_scan('c.pdf')
        self.app.scan_store.update(busy,status='analyzing')
        self.app.clear_files()
        self.app._refresh_scan_queue()
        tree=self.app.scan_tree
        self.assertEqual(tree.set(ready,'save'),'✓ Kaydedilebilir')
        self.assertEqual(tree.set(blocked,'save'),'⚠ Önce inceleyin')
        self.assertEqual(tree.set(busy,'save'),'… Analiz bitince')
        tree.selection_set(ready)
        self.root.update()
        self.assertIn('Kaydedilebilir',self.app.scan_note.get())
        tree.selection_set(blocked)
        self.root.update()
        self.assertIn('karar bekliyor',self.app.scan_note.get())
        self.assertIn('b.pdf',self.app.scan_note.get())
        tree.selection_set([ready,blocked,busy])
        self.root.update()
        note=self.app.scan_note.get()
        self.assertIn('3 tarama seçili: 1 kaydedilebilir, 2 atlanacak',note)
        self.assertIn('Analiz sürüyor',note)

    def test_open_scan_decisions_update_its_saveable_state_live(self):
        job_id=self._needs_decision_scan('a.pdf')
        self.app.clear_files()
        self.app._refresh_scan_queue()
        self.assertEqual(self.app.scan_tree.set(job_id,'save'),'⚠ Önce inceleyin')
        self.app.scan_tree.selection_set(job_id)
        self.app.open_scan()
        self.app.pages[1].decision='attachment'
        self.app._refresh_scan_queue()
        self.assertEqual(self.app.scan_tree.set(job_id,'save'),'✓ Kaydedilebilir')

    def test_single_approval_note_explains_why_the_button_is_disabled(self):
        app=self.app
        app._refresh_summary()
        self.assertEqual(str(app.export_btn.cget('state')),'disabled')
        self.assertIn('henüz analiz edilmedi',app.export_note.cget('text'))
        app.pages[0].state='review'
        app.pages[1].state='attachment'
        app._refresh_summary()
        self.assertIn('karar bekliyor',app.export_note.cget('text'))
        self.assertIn('ID 1',app.export_note.cget('text'))
        app.pages[0].decision='cover'
        app._refresh_summary()
        self.assertIn('numarası yok',app.export_note.cget('text'))
        app.pages[0].manual_barcode='REPORT'
        app._refresh_summary()
        self.assertEqual(str(app.export_btn.cget('state')),'normal')
        self.assertIn('Hazır: 1 PDF',app.export_note.cget('text'))
        app._set_busy(True)
        self.assertIn('Analiz sürüyor',app.export_note.cget('text'))
        self.assertEqual(str(app.export_btn.cget('state')),'disabled')
        app._set_busy(False)
        app.pages.clear()
        app._refresh_summary()
        self.assertIn('Henüz sayfa yok',app.export_note.cget('text'))

    def test_export_warning_names_the_actual_problem(self):
        with patch('arar.app.messagebox.showwarning') as warning:
            self.app.export()
        self.assertIn('henüz analiz edilmedi',warning.call_args.args[1])

    def test_incoming_scan_does_not_replace_review_and_manual_decisions_are_persistent(self):
        first=self._queued_scan()
        self.app.clear_files()
        self.app._refresh_scan_queue()
        self.app.open_scan()
        self.root.update()
        self.assertEqual(self.app.scan_job_id,first)
        self.app.pages[0].manual_barcode='USER'
        self.app.pages[0].decision='cover'
        self.app._save_scan_review()
        second=self._queued_scan('second.pdf')
        self.app.events.put(('scan_ready',second))
        self.pump_until(lambda:self.app.events.empty())
        self.assertEqual(self.app.scan_job_id,first)
        self.assertEqual(self.app.pages[0].number,'USER')
        self.app.clear_files()
        self.app._refresh_scan_queue()
        self.app.scan_tree.selection_set(first)
        self.app.open_scan()
        self.assertEqual((self.app.pages[0].number,self.app.pages[0].decision),('USER','cover'))

    def test_automatic_scan_completion_and_auto_save_never_open_completion_popups(self):
        job_id=self._queued_scan()
        self.app.settings.notify_analysis_done=True
        with patch('arar.app.messagebox.showinfo') as info,patch('arar.app.messagebox.showwarning') as warning:
            self.app.events.put(('scan_ready',job_id))
            self.app.events.put(('scan_saved',job_id,self.temp.name,1))
            self.pump_until(lambda:self.app.events.empty())
        info.assert_not_called()
        warning.assert_not_called()

    def test_scan_list_removal_clears_active_review_and_preserves_source_files(self):
        first=self._queued_scan()
        second=self._queued_scan('second.pdf')
        self.app.clear_files()
        self.app._refresh_scan_queue()
        self.app.scan_tree.selection_set(first)
        self.app.open_scan()
        self.root.update()
        self.app.scan_tree.selection_set(first)
        self.app.scan_remove_btn.invoke()
        self.assertEqual(self.app.scan_store.get(first)['status'],'dismissed')
        self.assertEqual(self.app.pages,[])
        self.assertIsNone(self.app.scan_job_id)
        self.assertNotIn(first,self.app.scan_ids)
        self.app.events.put(('scan_ready',first))
        self.pump_until(lambda:self.app.events.empty())
        self.assertFalse(self.app.scan_auto_open)
        self.app.scan_clear_btn.invoke()
        self.assertEqual(self.app.scan_store.get(second)['status'],'dismissed')
        self.assertEqual(self.app.scan_ids,[])
        for job in self.app.scan_store.jobs():
            self.assertTrue(Path(job['original']).exists())

    def test_scan_is_archived_only_after_user_export_and_source_is_preserved(self):
        job_id=self._queued_scan()
        self.app.clear_files()
        self.app._refresh_scan_queue()
        self.app.open_scan()
        archive=Path(self.temp.name)/'archive'
        self.app.settings.archive_dir=str(archive)
        self.assertFalse(archive.exists())
        with patch('arar.app.messagebox.showinfo'),patch('arar.app.messagebox.showerror') as error:
            self.app.export_btn.invoke()
            self.pump_until(lambda:not self.app.busy)
        error.assert_not_called()
        job=next(job for job in self.app.scan_store.jobs() if job['id']==job_id)
        self.assertEqual(job['status'],'done')
        self.assertTrue((Path(job['archive'])/'REPORT_Kategori 1.pdf').is_file())
        self.assertTrue((Path(job['archive'])/'Arar_onay.json').is_file())
        self.assertTrue(Path(job['original']).is_file())
        self.assertIsNone(self.app.scan_job_id)

    def test_running_watcher_ingests_and_analyzes_without_replacing_manual_workspace(self):
        incoming=Path(self.temp.name)/'incoming'
        incoming.mkdir()
        (incoming/'new.pdf').write_bytes(self.source.read_bytes())
        self.app.settings.auto_watch=True
        self.app.settings.input_dirs=[str(incoming)]
        self.app.settings.archive_dir=str(Path(self.temp.name)/'archive')
        self.app.scan_worker.watcher.stable_seconds=0
        original_pages=list(self.app.pages)
        def analyze(page,*args,**kwargs):
            page.state='cover' if page.index==0 else 'attachment'
            page.barcode='AUTO' if page.index==0 else ''
            page.target_found=page.index==0
            page.stamp='blue' if page.index==0 else 'none'
            return page
        with patch('arar.scanning.analyze_page',side_effect=analyze):
            self.pump_until(lambda:any(job['status']=='review' for job in self.app.scan_store.jobs()))
        self.assertEqual(self.app.pages,original_pages)
        self.assertEqual(self.app.sources,[str(self.source)])
        self.assertFalse(Path(self.app.settings.archive_dir).exists())
        self.app.settings.auto_watch=False

    def test_manual_multi_source_export_rolls_back_if_later_source_fails(self):
        second=Path(self.temp.name)/'second.pdf'
        second.write_bytes(self.source.read_bytes())
        self.app.pages=[PageResult(str(self.source),0,state='cover',barcode='A'),
                        PageResult(str(second),0,state='cover',barcode='B')]
        self.app.sources=[str(self.source),str(second)]
        self.app._refresh()
        archive=Path(self.temp.name)/'archive'
        self.app.settings.archive_dir=str(archive)
        second.unlink()
        with patch('arar.app.messagebox.showerror') as error:
            self.app.export()
            self.pump_until(lambda:not self.app.busy)
        error.assert_called_once()
        self.assertEqual(list(archive.rglob('*.pdf')),[])
        self.assertEqual(list(archive.rglob('Arar_onay.json')),[])

    def test_defaults_restore_every_setting_only_after_save(self):
        previous=Settings(grouping='sequential',confirm_cover=False,pause_on_cover_or_review=True,
            notify_analysis_done=False,stamp_threshold=95,scan_stamp_threshold=90,
            review_missing_stamp=False,review_mixed_stamp=False,review_plain_stamp=False,
            examples_dir=self.temp.name)
        previous.faint_blue_as_blue=True
        previous.auto_save_scans=True
        self.app.settings=previous
        with patch('arar.models.ROOT',Path(self.temp.name)):
            previous.save()
            self.app.show_settings()
            self.root.update()
            dialog=next(widget for widget in self.root.winfo_children() if isinstance(widget,tk.Toplevel))
            reset=next(widget for widget in self.descendants(dialog) if widget.winfo_class()=='TButton'
                       and widget.cget('text')=='Varsayılana dön')
            reset.invoke()
            self.root.update()
            inputs=[widget for widget in self.descendants(dialog) if widget.winfo_class()=='TSpinbox']
            self.assertEqual([widget.get() for widget in inputs],['85','74'])
            self.assertIs(self.app.settings,previous)
            self.assertEqual(Settings.load().stamp_threshold,95)
            save=next(widget for widget in self.descendants(dialog) if widget.winfo_class()=='TButton'
                      and widget.cget('text')=='Ayarları kaydet')
            save.invoke()
            self.root.update()
            self.assertEqual(asdict(self.app.settings),asdict(Settings()))
            self.assertEqual(asdict(Settings.load()),asdict(Settings()))

    def test_stamp_explanations_and_footer_fit_in_settings_window(self):
        self.app.show_settings()
        self.root.update()
        dialog=next(widget for widget in self.root.winfo_children() if isinstance(widget,tk.Toplevel))
        tabs=next(widget for widget in dialog.winfo_children() if widget.winfo_class()=='TNotebook')
        tabs.select(1)
        self.root.update()
        accuracy=dialog.nametowidget(tabs.tabs()[1])
        text=' '.join(widget.cget('text') for widget in accuracy.winfo_children() if widget.winfo_class()=='Label')
        self.assertIn('%85 doğru sonuç garantisi anlamına gelmez',text)
        self.assertIn('yuvarlak halka',text)
        self.assertIn('ayrı görsellerden',text)
        self.assertIn('amamı tek bir',text)
        self.assertIn('yanlış eşleşmeler artabilir',text)
        for widget in accuracy.winfo_children():
            self.assertLessEqual(widget.winfo_y()+widget.winfo_height(),accuracy.winfo_height())
        tabs.select(2)
        self.root.update()
        decisions=dialog.nametowidget(tabs.tabs()[2])
        for widget in decisions.winfo_children():
            self.assertLessEqual(widget.winfo_y()+widget.winfo_height(),decisions.winfo_height())
        for widget in self.descendants(dialog):
            if widget.winfo_class()=='TButton' and widget.cget('text') in ('Varsayılana dön','Ayarları kaydet'):
                self.assertLessEqual(widget.winfo_rooty()+widget.winfo_height(),dialog.winfo_rooty()+dialog.winfo_height())
        dialog.destroy()

    def test_page_headings_sort_without_changing_pdf_order_or_selection_identity(self):
        self.app.pages=[PageResult(str(self.source),0,state='cover',barcode='B10'),
                        PageResult(str(self.source),1,state='attachment',barcode='B2'),
                        PageResult(str(self.source),9,state='review',barcode='B1')]
        self.app._refresh()
        self.root.update()
        tree=self.app.page_tree
        self.root.tk.call(tree.heading('page','command'))
        self.assertEqual(tree.get_children(),('0','1','2'))
        self.root.tk.call(tree.heading('page','command'))
        self.assertEqual(tree.get_children(),('2','1','0'))
        self.assertIn('▼',tree.heading('page','text'))
        self.app.sort_pages('state')
        self.assertEqual(tree.get_children(),('1','2','0'))
        self.app.sort_pages('state')
        self.assertEqual(tree.get_children(),('0','2','1'))
        self.app.sort_pages('number')
        self.assertEqual(tree.get_children(),('2','1','0'))
        tree.selection_set('1')
        self.root.update()
        self.assertEqual(self.app.selected,1)
        self.app.pages[0].manual_barcode='B0'
        self.app._update_row(0,self.app.pages[0])
        self.assertEqual(tree.get_children(),('0','2','1'))
        self.assertEqual(tree.selection(),('1',))
        self.assertEqual([p.index for p in self.app.pages],[0,1,9])
        groups,_=build_groups(self.app.pages,self.app.settings.grouping)
        self.assertEqual([p.index for p in groups[0].pages],[0,1])
        with patch('arar.app.messagebox.askyesno',return_value=True):
            self.app.barcode_var.set('MANUAL')
            self.app.cover_btn.invoke()
        self.assertEqual(self.app.pages[1].manual_barcode,'MANUAL')
        self.assertEqual(self.app.pages[1].decision,'cover')
        self.assertFalse(self.app.pages[0].decision)

    def test_multiple_selected_sources_are_removed_without_deleting_files(self):
        original=self.source.read_bytes()
        second=Path(self.temp.name)/'second.pdf'
        third=Path(self.temp.name)/'third.pdf'
        second.write_bytes(original)
        third.write_bytes(original)
        self.app.sources=[str(self.source),str(second),str(third)]
        self.app.pages=[PageResult(source,0) for source in self.app.sources]
        self.app._refresh()
        self.root.update()
        self.assertEqual(self.app.source_list.cget('selectmode'),'extended')
        self.app.source_list.selection_set(0)
        self.app.source_list.selection_set(2)
        self.app.remove_btn.invoke()
        self.root.update()
        self.assertEqual(self.app.sources,[str(second)])
        self.assertEqual([p.source for p in self.app.pages],[str(second)])
        for path in (self.source,second,third):
            self.assertEqual(path.read_bytes(),original)
        self.app.source_list.selection_set(0)
        self.app.remove_btn.invoke()
        self.root.update()
        self.assertFalse(self.app.pages)
        self.assertFalse(self.app.page_tree.get_children())

    def test_new_settings_and_example_folder_are_saved(self):
        with patch('arar.models.ROOT',Path(self.temp.name)):
            self.app.show_settings()
            self.root.update()
            dialog=next(widget for widget in self.root.winfo_children() if isinstance(widget,tk.Toplevel))
            self.assertFalse([widget for widget in self.descendants(dialog) if widget.winfo_class()=='TCheckbutton'
                              and 'başka barkod' in widget.cget('text')])
            sequential=next(widget for widget in self.descendants(dialog) if widget.winfo_class()=='TRadiobutton'
                            and widget.cget('text')=='Her yeni kapakta ayrı belge başlat')
            self.assertTrue(any(widget.winfo_class()=='TRadiobutton' and 'ortak devam' in widget.cget('text')
                                for widget in self.descendants(dialog)))
            sequential.invoke()
            missing=next(widget for widget in self.descendants(dialog) if widget.winfo_class()=='TCheckbutton'
                         and widget.cget('text')=='Mühür bulunamazsa kullanıcı incelemesine al')
            missing.invoke()
            choose=next(widget for widget in self.descendants(dialog) if widget.winfo_class()=='TButton'
                        and widget.cget('text')=='Klasör seç')
            with patch('arar.app.filedialog.askdirectory',return_value=self.temp.name):
                choose.invoke()
            save=next(widget for widget in self.descendants(dialog) if widget.winfo_class()=='TButton' and widget.cget('text')=='Ayarları kaydet')
            save.invoke()
            self.root.update()
            loaded=Settings.load()
            self.assertEqual(loaded.grouping,'sequential')
            self.assertFalse(loaded.review_missing_stamp)
            self.assertEqual(Path(loaded.examples_dir),Path(self.temp.name).resolve())

    def test_example_folder_messages_and_recursive_pdf_import(self):
        with patch('arar.app.messagebox.showinfo') as info,patch('arar.app.messagebox.showwarning') as warning:
            self.app.example_btn.invoke()
            info.assert_called_once()
            self.assertIn('Ayarlar',info.call_args.args[1])
            empty=Path(self.temp.name)/'empty'
            empty.mkdir()
            self.app.settings.examples_dir=str(empty)
            self.app.example_btn.invoke()
            warning.assert_called_once()
            self.assertIn('Klasörde PDF dosyası yok',warning.call_args.args[1])
        with patch('arar.app.messagebox.showerror') as error:
            self.app.settings.examples_dir=str(empty/'missing')
            self.app.example_btn.invoke()
            error.assert_called_once()
        nested=empty/'nested'
        nested.mkdir()
        destination=nested/'example.PDF'
        destination.write_bytes(self.source.read_bytes())
        self.app.settings.examples_dir=str(empty)
        with patch.object(self.app,'_import') as imported:
            self.app.example_btn.invoke()
            imported.assert_called_once_with([destination])

    def test_review_counter_excludes_attachments_waiting_for_cover(self):
        self.app.pages[0].state='review'
        self.app.pages[1].state='attachment'
        self.app._refresh()
        self.root.update()
        self.assertEqual(self.app.stats[2].cget('text'),'1')
        self.assertEqual(self.app.page_tree.item('1','tags'),('attachment',))
        self.assertEqual(str(self.app.export_btn.cget('state')),'disabled')
        self.app.pages[0].decision='cover'
        self.app.pages[0].manual_barcode='MANUAL'
        self.app._refresh_summary()
        self.assertEqual(self.app.stats[2].cget('text'),'0')
        self.assertEqual(str(self.app.export_btn.cget('state')),'normal')

    def test_reanalysis_resets_rows_scroll_progress_and_old_preview(self):
        self.app.pages=[PageResult(str(self.source),i,state='attachment') for i in range(35)]
        self.app._refresh()
        self.root.update()
        self.app.page_tree.selection_set('34')
        self.app.page_tree.yview_moveto(1)
        self.root.update()
        old_generation=self.app.preview_generation
        self.app.preview_cache[(str(self.source),1)]=('old',None)
        entered=threading.Event()
        def analyze(result,cancel,**kwargs):
            entered.set()
            self.gate.wait(10)
            result.state='cover' if result.index==0 else 'attachment'
            result.barcode='FIRST' if result.index==0 else ''
            return result
        with patch('arar.app.analyze_page',side_effect=analyze):
            self.app.analyze()
            self.pump_until(entered.is_set)
            self.assertEqual(self.app.page_tree.selection(),('0',))
            self.assertEqual(self.app.page_tree.yview()[0],0)
            self.assertEqual(self.app.pages[34].state,'pending')
            self.assertEqual(self.app.page_tree.item('34','values')[2],'Bekliyor')
            self.assertEqual(self.app.page_tree.item('34','values')[0],'35')  # sequential ID
            self.assertEqual(float(self.app.progress.cget('value')),0)
            self.assertNotIn((str(self.source),1),self.app.preview_cache)
            self.app.events.put(('preview',old_generation,(str(self.source),1),('old',None)))
            self.pump_until(lambda:self.app.events.empty())
            self.assertNotIn((str(self.source),1),self.app.preview_cache)
            self.gate.set()
            self.pump_until(lambda:not self.app.busy)

    def test_first_page_error_is_displayed(self):
        def analyze(result,cancel,**kwargs):
            result.state='review' if result.index==0 else 'attachment'
            result.first_page_error=result.index==0
            result.reason='İlk sayfada Receiving Report No ve herhangi bir mühür bulunamadı.'
            return result
        with patch('arar.app.analyze_page',side_effect=analyze),patch('arar.app.messagebox.showerror') as error:
            self.app.analyze()
            self.pump_until(lambda:not self.app.busy)
            error.assert_called_once()
            self.assertEqual(error.call_args.args[0],'İlk sayfa kontrolü')
            self.assertEqual(self.app.pages[1].state,'pending')

    def test_first_page_with_barcode_or_stamp_does_not_prompt_or_stop(self):
        for stamp,barcode in (('mixed','FIRST'),('black','FIRST'),('faint','FIRST'),
                              ('none','FIRST'),('blue',''),('black','')):
            with self.subTest(stamp=stamp,barcode=barcode):
                self.app.pages=[PageResult(str(self.source),i) for i in range(2)]
                processed=[]
                def analyze(result,cancel,**kwargs):
                    processed.append(result.index)
                    result.state='review' if result.index==0 else 'attachment'
                    result.barcode=barcode if result.index==0 else ''
                    result.target_found=result.index==0 and bool(barcode)
                    result.stamp=stamp if result.index==0 else 'none'
                    return result
                with patch('arar.app.analyze_page',side_effect=analyze), \
                        patch('arar.app.messagebox.askyesno') as question, \
                        patch('arar.app.messagebox.showerror') as error:
                    self.app.analyze()
                    self.pump_until(lambda:not self.app.busy)
                question.assert_not_called()
                error.assert_not_called()
                self.assertEqual(processed,[0,1])
                # By default black or faint stamps on a report page also need review.
                self.assertEqual(self.app.pages[0].effective_state,'review')
                self.assertFalse(self.app.pages[0].first_page_error)

    def test_nonblue_pages_follow_review_settings_without_prompting(self):
        cases=[(stamp,field,ask) for stamp,field in (('mixed','review_mixed_stamp'),('black','review_plain_stamp'),
               ('faint','review_plain_stamp')) for ask in (False,True)]
        for stamp,field,ask in cases:
            with self.subTest(stamp=stamp,ask=ask):
                expected='review' if ask else 'attachment'
                self.app.pages=[PageResult(str(self.source),i) for i in range(3)]
                setattr(self.app.settings,field,ask)
                def analyze(result,cancel,**kwargs):
                    result.barcode='FIRST' if result.index==0 else 'LATER' if result.index==2 else ''
                    result.target_found=result.index in (0,2)
                    result.stamp='blue' if result.index==0 else stamp if result.index==2 else 'none'
                    result.state='cover' if result.index==0 else 'review' if result.index==2 else 'attachment'
                    return result
                with patch('arar.app.analyze_page',side_effect=analyze), \
                        patch('arar.app.messagebox.askyesno',return_value=True) as question:
                    self.app.analyze()
                    self.pump_until(lambda:not self.app.busy)
                question.assert_not_called()
                self.assertEqual(self.app.pages[2].effective_state,expected)
    def test_consecutive_covers_do_not_prompt(self):
        def analyze(result,cancel,**kwargs):
            result.barcode='FIRST' if result.index==0 else 'SECOND'
            result.target_found=True
            result.stamp='blue'
            result.state='cover'
            return result
        with patch('arar.app.analyze_page',side_effect=analyze), \
                patch('arar.app.messagebox.askyesno') as question, \
                patch('arar.app.messagebox.askokcancel') as continuation, \
                patch('arar.app.messagebox.showerror') as error:
            self.app.analyze()
            self.pump_until(lambda:not self.app.busy)
        question.assert_not_called()
        continuation.assert_not_called()
        error.assert_not_called()
        self.assertEqual([page.effective_state for page in self.app.pages],['cover','cover'])

    def pdf(self,name,count):
        path=Path(self.temp.name)/name
        writer=PdfWriter()
        for _ in range(count):
            writer.add_blank_page(width=595,height=842)
        with path.open('wb') as handle:
            writer.write(handle)
        return str(path)

    def run_analysis(self,states,start=None):
        """Analyze self.app.pages with page i decided as states[i]; returns the notice mock."""
        def analyze(result,cancel,**kwargs):
            state=states[result.index]
            cover=state=='cover'
            # Unique per PDF: the same number twice would be a second cover (rule 7).
            other='' if result.source==self.app.sources[0] else '-'+Path(result.source).stem
            result.barcode=f'R{result.index}{other}' if cover else ''
            result.target_found=cover
            result.stamp='blue' if cover else 'none'
            result.state=state
            return result
        with patch('arar.app.analyze_page',side_effect=analyze), \
                patch('arar.app.messagebox.showinfo') as notice:
            (self.app.analyze if start is None else self.app.continue_analysis)()
            self.pump_until(lambda:not self.app.busy)
        return notice

    def load_documents(self,states,sources=None):
        source=self.pdf('scan.pdf',len(states))
        sources=sources or [source]*len(states)
        self.app.pages=[PageResult(path,i) for i,path in enumerate(sources)]
        self.app.sources=list(dict.fromkeys(sources))
        self.app._refresh()

    def test_cover_after_following_page_stops_and_continue_resumes(self):
        self.app.settings.pause_on_cover_or_review=True
        states=['cover','attachment','cover','attachment','cover']
        self.load_documents(states)
        notice=self.run_analysis(states)
        notice.assert_called_once()
        self.assertEqual(notice.call_args.args[0],'Tarama durduruldu')
        self.assertIn('Taramaya devam et',notice.call_args.args[1])
        self.assertEqual([p.effective_state for p in self.app.pages],['cover','attachment','cover','pending','pending'])
        self.assertEqual(self.app.page_tree.selection(),('2',))
        self.assertEqual(str(self.app.continue_btn.cget('state')),'normal')
        self.assertEqual(str(self.app.stop_btn.cget('state')),'disabled')
        # The cover at the last page needs no stop: nothing is left to scan.
        notice=self.run_analysis(states,start=True)
        notice.assert_not_called()
        self.assertEqual([p.effective_state for p in self.app.pages],states)
        self.assertEqual(str(self.app.continue_btn.cget('state')),'disabled')

    def test_review_page_stops_the_scan(self):
        self.app.settings.pause_on_cover_or_review=True
        states=['cover','attachment','review','attachment']
        self.load_documents(states)
        self.run_analysis(states).assert_called_once()
        self.assertEqual([p.effective_state for p in self.app.pages],['cover','attachment','review','pending'])

    def test_manual_stop_can_be_continued(self):
        states=['cover','attachment','attachment']
        self.load_documents(states)
        for page in self.app.pages[1:]:
            page.state='pending'
        self.app.pages[0].state='cover'
        self.app.pages[0].barcode='R0'
        self.app._refresh()
        self.assertEqual(str(self.app.continue_btn.cget('state')),'normal')
        self.run_analysis(states,start=True).assert_not_called()
        self.assertEqual([p.effective_state for p in self.app.pages],states)

    def test_no_stop_when_off_for_adjacent_covers_or_a_new_pdf(self):
        self.assertFalse(Settings().pause_on_cover_or_review)
        states=['cover','attachment','cover','attachment']
        self.load_documents(states)
        self.run_analysis(states).assert_not_called()
        self.app.settings.pause_on_cover_or_review=True
        states=['cover','cover','attachment']
        self.load_documents(states)
        self.run_analysis(states).assert_not_called()
        other=self.pdf('other.pdf',3)
        states=['cover','attachment','cover','attachment']
        self.load_documents(states,sources=[self.pdf('first.pdf',2)]*2+[other]*2)
        for i,page in enumerate(self.app.pages):
            page.index=i%2
        self.run_analysis(['cover','attachment']*2).assert_not_called()

    def test_saving_during_a_stop_keeps_the_open_document_and_removes_saved_pages(self):
        self.app.settings.pause_on_cover_or_review=True
        self.app.settings.archive_dir=str(Path(self.temp.name)/'archive')
        states=['cover','attachment','cover','cover','attachment','cover','attachment']
        self.load_documents(states)
        self.run_analysis(states)
        # Stopped at the cover on page 2: only the first document is closed.
        self.assertEqual([p.effective_state for p in self.app.pages][:4],states[:3]+['pending'])
        self.assertEqual(self.app._export_pages(),self.app.pages[:2])
        self.assertEqual(str(self.app.export_btn.cget('state')),'normal')
        self.assertIn('tamamlanan 1 belge',self.app.export_note.cget('text'))
        remaining=self.app.pages[2:]
        with patch('arar.app.messagebox.showinfo'):
            self.app.export_btn.invoke()
            self.pump_until(lambda:not self.app.busy)
        saved=list((Path(self.temp.name)/'archive').rglob('*.pdf'))
        self.assertEqual([path.name for path in saved],['R0_Kategori 1.pdf'])
        self.assertEqual(self.app.pages,remaining)
        self.assertEqual(self.app.page_tree.get_children(),tuple(str(i) for i in range(len(remaining))))
        self.assertEqual(str(self.app.continue_btn.cget('state')),'normal')
        # Nothing is closed yet in what is left, so a second save cannot repeat the first.
        self.assertEqual(self.app._export_pages(),[])
        self.assertEqual(str(self.app.export_btn.cget('state')),'disabled')
        # Next stop is the cover on page 5. Adjacent covers 2 and 3 share page 4
        # and are closed now; the document of page 5 stays open.
        self.run_analysis(states,start=True).assert_called_once()
        self.assertEqual([p.index for p in self.app._export_pages()],[2,3,4])
        self.run_analysis(states,start=True).assert_not_called()
        self.assertEqual(self.app._export_pages(),self.app.pages)

    def split_analysis(self,page,*args,separator_barcode='',split=False,**kwargs):
        page.state='separator' if page.index==1 else 'attachment'
        page.split=separator_barcode if split else ''
        return page

    def test_separator_settings_are_checked_saved_and_fit_in_dialog(self):
        with patch('arar.models.ROOT',Path(self.temp.name)):
            self.app.show_settings()
            self.root.update()
            dialog=next(widget for widget in self.root.winfo_children() if isinstance(widget,tk.Toplevel))
            tabs=next(widget for widget in dialog.winfo_children() if widget.winfo_class()=='TNotebook')
            tabs.select(5)
            self.root.update()
            tab=dialog.nametowidget(tabs.tabs()[5])
            for widget in tab.winfo_children():
                self.assertLessEqual(widget.winfo_y()+widget.winfo_reqheight(),tab.winfo_height())
            next(widget for widget in self.descendants(tab) if widget.winfo_class()=='TCheckbutton'
                 and 'ayraç sayfasına göre ayır' in widget.cget('text')).invoke()
            save=next(widget for widget in self.descendants(dialog) if widget.winfo_class()=='TButton'
                      and widget.cget('text')=='Ayarları kaydet')
            with patch('arar.app.messagebox.showerror') as error:
                save.invoke()
                error.assert_called_once()          # no barcode text yet
            next(widget for widget in self.descendants(tab) if widget.winfo_class()=='TEntry').insert(0,' AYRAC ')
            save.invoke()
            self.root.update()
            loaded=Settings.load()
            self.assertEqual((loaded.separator_barcode,loaded.split_by_separator),('AYRAC',True))

    def test_splitting_pauses_at_a_separator_and_saves_across_pdfs(self):
        second=Path(self.temp.name)/'second.pdf'
        second.write_bytes(self.source.read_bytes())
        self.app.pages=[PageResult(str(self.source),i) for i in range(2)]+[PageResult(str(second),i) for i in range(2)]
        self.app.sources=[str(self.source),str(second)]
        archive=Path(self.temp.name)/'archive'
        self.app.settings=Settings(notify_analysis_done=False,pause_on_cover_or_review=True,separator_barcode='AYRAC',
                                   split_by_separator=True,archive_dir=str(archive))
        self.app._refresh()
        with patch('arar.app.analyze_page',side_effect=self.split_analysis), \
                patch('arar.app.messagebox.showinfo') as info:
            self.app.analyze()
            self.pump_until(lambda:not self.app.busy)
            self.assertIn('Ayraç',info.call_args.args[1])
            self.assertEqual([p.state for p in self.app.pages],['attachment','separator','pending','pending'])
            self.assertEqual(len(self.app._export_pages()),2)       # the closed document can be saved now
            self.app.continue_analysis()
            self.pump_until(lambda:not self.app.busy)
            self.app.pages[1].decision='attachment'                  # not a separator after all: PDFs join
            self.app._refresh_summary()
            self.app.export()
            self.pump_until(lambda:not self.app.busy)
        saved=list(archive.rglob('*.pdf'))
        self.assertEqual([path.name for path in saved],['Belge_001_Kategori 1.pdf'])
        from pypdf import PdfReader
        self.assertEqual(len(PdfReader(saved[0]).pages),3)

    def test_changed_splitting_setting_restarts_a_stopped_analysis(self):
        self.app.pages[0].state='cover'
        self.app.settings=Settings(notify_analysis_done=False,separator_barcode='AYRAC',split_by_separator=True)
        with patch('arar.app.analyze_page',side_effect=self.split_analysis):
            self.app.continue_analysis()
            self.pump_until(lambda:not self.app.busy)
        self.assertEqual([page.split for page in self.app.pages],['AYRAC','AYRAC'])

    def test_header_opens_help_and_footer_shows_the_version(self):
        from arar import __version__
        self.assertIsNotNone(self.app.logo)
        self.assertEqual(self.app.version_label.cget('text'),f'Arar v{__version__}  •  ZORKAS A.Ş.')
        self.root.geometry('1120x760')
        self.root.update()
        for widget in (self.app.help_btn,self.app.version_label):
            self.assertGreaterEqual(widget.winfo_width(),widget.winfo_reqwidth())
            self.assertLessEqual(widget.winfo_rootx()+widget.winfo_width(),self.root.winfo_rootx()+self.root.winfo_width())
        with patch('arar.app.webbrowser.open',return_value=True) as browser, \
                patch('arar.app.messagebox.showinfo') as info:
            self.app.help_btn.invoke()
            browser.assert_called_once_with('https://zorkas.com')
            info.assert_not_called()
            browser.return_value=False
            self.app.help_btn.invoke()
            self.assertIn('https://zorkas.com',info.call_args.args[1])

    def test_missing_icons_do_not_stop_the_application(self):
        with patch('arar.app.ICONS',Path(self.temp.name)):
            self.app._load_icons()
        self.assertIsNone(self.app.logo)

    def choose_category(self,index):
        self.app.category_box.current(index)
        self.app.category_box.event_generate('<<ComboboxSelected>>')
        self.root.update()

    def test_manual_analysis_and_saving_need_a_category(self):
        self.app.manual_category=''
        self.app._show_category()
        self.assertEqual(self.app.category_var.get(),'Kategori seçin…')
        with patch('arar.app.messagebox.showwarning') as warning,patch('arar.app.analyze_page') as analyze:
            self.app.analyze()
            self.app.pages[0].state='attachment'
            self.app.continue_analysis()
            self.app.export()
            self.assertEqual(warning.call_count,3)
            analyze.assert_not_called()
        self.assertFalse(self.app.busy)
        self.assertIn('Kategori',self.app._export_problem())
        self.choose_category(1)
        self.assertEqual(self.app.manual_category,'Kategori 2')
        with patch('arar.app.analyze_page',side_effect=self.split_analysis):
            self.app.analyze()
            self.assertEqual(str(self.app.category_box.cget('state')),'disabled')
            self.pump_until(lambda:not self.app.busy)
        self.assertEqual([page.state for page in self.app.pages],['attachment','separator'])
        self.assertEqual(str(self.app.category_box.cget('state')),'readonly')

    def test_category_is_saved_in_folder_file_name_and_records(self):
        import json
        self.app.pages[0].state,self.app.pages[0].barcode='cover','A'
        self.app.pages[1].state='attachment'
        self.choose_category(2)
        self.assertEqual(self.app.group_tree.item('0','values')[0],'A_Kategori 3.pdf')
        archive=Path(self.temp.name)/'archive'
        self.app.settings.archive_dir=str(archive)
        with patch('arar.app.messagebox.showinfo'):
            self.app.export()
            self.pump_until(lambda:not self.app.busy)
        saved,=archive.rglob('*.pdf')
        self.assertEqual((saved.name,saved.parent.parent.name),('A_Kategori 3.pdf','Kategori 3'))
        report=json.loads((saved.parent/'Arar_islem_raporu.json').read_text(encoding='utf-8'))
        marker=json.loads((saved.parent/'Arar_onay.json').read_text(encoding='utf-8'))
        self.assertEqual((report['belgeler'][0]['kategori'],marker['kategori']),('Kategori 3','Kategori 3'))
        self.app.clear_files()
        self.assertEqual(self.app.category_var.get(),'Kategori 3')      # kept until changed

    def test_open_scan_shows_and_changes_its_own_category(self):
        self.app.clear_files()
        stat=self.source.stat()
        store=self.app.scan_store
        job_id=store.enqueue(self.source,'Tarama_1',(stat.st_size,stat.st_mtime_ns),'Kategori 2')
        store.update(job_id,status='review')
        self.app._refresh_scan_queue()
        self.app.scan_tree.selection_set(job_id)
        self.app.open_scan()
        self.assertEqual(self.app.category_var.get(),'Kategori 2')
        self.choose_category(2)
        self.assertEqual(store.get(job_id)['category'],'Kategori 3')
        self.assertEqual(self.app.scan_tree.set(job_id,'category'),'Kategori 3')
        self.app.clear_files()
        self.assertEqual((self.app.category_var.get(),self.app.manual_category),('Kategori 1','Kategori 1'))

    def test_scans_get_the_category_chosen_for_incoming_scans(self):
        app=self.app
        app.settings.auto_watch,app.settings.input_dirs=True,['C:/in']
        app._show_category()
        self.assertEqual((app.incoming_var.get(),app.incoming_label.cget('fg')),('Kategori seçin…',AMBER))
        app.incoming_box.current(2)
        app.incoming_box.event_generate('<<ComboboxSelected>>')
        self.root.update()
        self.assertEqual((app.scan_worker.category,app.incoming_var.get()),('Kategori 2','Kategori 2'))
        self.assertNotEqual(app.incoming_label.cget('fg'),AMBER)
        self.assertEqual(app.manual_category,'Kategori 1')      # PDFs added by hand keep their own
        app._toggle_scans()
        self.root.update()
        self.assertTrue(app.incoming_box.winfo_ismapped())      # also with the list folded away
        app._toggle_scans()
        app.incoming_box.current(0)
        app.incoming_box.event_generate('<<ComboboxSelected>>')
        self.assertEqual((app.scan_worker.category,app.incoming_var.get()),('','Kategori seçin…'))
        app.settings.input_categories={'C:/in':'Kategori 3'}
        app._show_category()
        self.assertNotEqual(app.incoming_label.cget('fg'),AMBER)      # every folder has its own

    def test_listed_scans_need_a_category_before_saving_and_get_it_together(self):
        app=self.app
        ids=[self._queued_scan(name) for name in ('a.pdf','b.pdf')]
        app.scan_store.set_category(ids,'')
        app.clear_files()
        app._refresh_scan_queue()
        tree=app.scan_tree
        self.assertEqual((tree.set(ids[0],'category'),tree.set(ids[0],'save')),('Seçilmedi','⚠ Kategori seçin'))
        tree.selection_set(ids)
        self.root.update()
        self.assertIn('Kategori seçilmedi',app.scan_note.get())
        with patch('arar.app.messagebox.showinfo') as info:
            app.approve_selected_scans()
        self.assertIn('Kategori seçilmedi',info.call_args.args[1])
        app.scan_category_box.current(1)
        app.scan_category_box.event_generate('<<ComboboxSelected>>')
        self.root.update()
        self.assertEqual([app.scan_store.get(i)['category'] for i in ids],['Kategori 2']*2)
        self.assertEqual((tree.set(ids[1],'category'),tree.set(ids[1],'save')),('Kategori 2','✓ Kaydedilebilir'))
        self.assertEqual(app.scan_category_box.get(),'Kategori ver…')

    def test_categories_are_edited_and_given_to_input_folders_in_settings(self):
        folder=Path(self.temp.name)/'input'
        folder.mkdir()
        self.app.scan_worker.category='Kategori 2'     # removed below
        with patch('arar.models.ROOT',Path(self.temp.name)):
            self.app.settings.input_dirs=[str(folder)]
            self.app.show_settings()
            self.root.update()
            dialog=next(widget for widget in self.root.winfo_children() if isinstance(widget,tk.Toplevel))
            tabs=next(widget for widget in dialog.winfo_children() if widget.winfo_class()=='TNotebook')
            scanning,tab=(dialog.nametowidget(tabs.tabs()[index]) for index in (4,6))
            def find(parent,kind,text=None):
                return next(widget for widget in self.descendants(parent) if widget.winfo_class()==kind
                            and (text is None or widget.cget('text')==text))
            for index,frame in ((4,scanning),(6,tab)):
                tabs.select(index)
                self.root.update()
                for widget in frame.winfo_children():
                    self.assertLessEqual(widget.winfo_y()+widget.winfo_reqheight(),frame.winfo_height())
            self.assertLessEqual(tabs.bbox(6)[0]+tabs.bbox(6)[2] if tabs.bbox(6) else 0,tabs.winfo_width())
            tree,box=find(scanning,'Treeview'),find(scanning,'TCombobox')
            tree.selection_set('0')
            box.configure(values=['Atamayı kaldır','Kategori 1','Kategori 2','Kategori 3'])
            box.current(1)
            box.event_generate('<<ComboboxSelected>>')
            self.root.update()
            self.assertEqual(tree.item('0','values')[2],'Kategori 1')
            entry,names=find(tab,'TEntry'),find(tab,'Listbox')
            def type_name(text):
                entry.delete(0,'end')
                entry.insert(0,text)
            with patch('arar.app.messagebox.showerror') as error:
                for wrong in ('','A/B','kategori 2'):
                    type_name(wrong)
                    find(tab,'TButton','Ekle').invoke()
                self.assertEqual(error.call_count,3)
            type_name('İrsaliye')
            find(tab,'TButton','Ekle').invoke()
            names.selection_clear(0,'end')
            names.selection_set(0)
            type_name('Fatura')
            find(tab,'TButton','Adını değiştir').invoke()
            names.selection_clear(0,'end')
            names.selection_set(1)
            find(tab,'TButton','Seçileni kaldır').invoke()
            find(dialog,'TButton','Ayarları kaydet').invoke()
            self.root.update()
            loaded=Settings.load()
        self.assertEqual(loaded.categories,['Fatura','Kategori 3','İrsaliye'])
        self.assertEqual(loaded.input_categories,{str(folder):'Fatura'})
        self.assertEqual((self.app.manual_category,self.app.category_var.get()),('Fatura','Fatura'))
        self.assertEqual((self.app.scan_worker.category,self.app.incoming_var.get()),('','Kategori seçin…'))

    def test_pause_setting_is_saved(self):
        with patch('arar.models.ROOT',Path(self.temp.name)):
            self.app.show_settings()
            self.root.update()
            dialog=next(widget for widget in self.root.winfo_children() if isinstance(widget,tk.Toplevel))
            option=next(widget for widget in self.descendants(dialog) if widget.winfo_class()=='TCheckbutton'
                        and widget.cget('text')=='Kapak veya kapak olabilecek sayfa bulununca taramayı durdur')
            self.assertFalse(option.instate(['selected']))
            option.invoke()
            save=next(widget for widget in self.descendants(dialog) if widget.winfo_class()=='TButton'
                      and widget.cget('text')=='Ayarları kaydet')
            save.invoke()
            self.root.update()
            self.assertTrue(Settings.load().pause_on_cover_or_review)
    def test_stamp_review_settings_are_saved(self):
        with patch('arar.models.ROOT',Path(self.temp.name)):
            self.app.show_settings()
            self.root.update()
            dialog=next(widget for widget in self.root.winfo_children() if isinstance(widget,tk.Toplevel))
            fields=[widget for widget in self.descendants(dialog) if widget.winfo_class()=='TCheckbutton'
                    and widget.cget('text') in ('Mavi + renksiz mühür birlikteyse incelemeye al','Yalnızca renksiz mühür varsa incelemeye al')]
            self.assertEqual([widget.instate(['selected']) for widget in fields],[True,True])
            for widget in fields:
                widget.invoke()
            save=next(widget for widget in self.descendants(dialog) if widget.winfo_class()=='TButton'
                      and widget.cget('text')=='Ayarları kaydet')
            save.invoke()
            self.root.update()
            loaded=Settings.load()
            self.assertEqual([loaded.review_mixed_stamp,loaded.review_plain_stamp],[False,False])
    def test_faint_blue_setting_is_saved_and_restored_in_dialog(self):
        with patch('arar.models.ROOT',Path(self.temp.name)):
            for expected in (False,True):
                self.app.show_settings()
                self.root.update()
                dialog=next(widget for widget in self.root.winfo_children() if isinstance(widget,tk.Toplevel))
                option=next(widget for widget in self.descendants(dialog) if widget.winfo_class()=='TCheckbutton'
                            and widget.cget('text')=='Soluk mavi mühürleri mavi olarak işle')
                self.assertEqual(option.instate(['selected']),expected)
                option.invoke()
                save=next(widget for widget in self.descendants(dialog) if widget.winfo_class()=='TButton'
                          and widget.cget('text')=='Ayarları kaydet')
                save.invoke()
                self.root.update()
                self.assertEqual(Settings.load().faint_blue_as_blue,not expected)

    def test_analysis_uses_snapshot_of_selected_stamp_thresholds(self):
        values=[]
        self.app.settings.stamp_threshold=78
        self.app.settings.scan_stamp_threshold=68
        self.app.settings.faint_blue_as_blue=True
        def analyze(result,cancel,**thresholds):
            values.append(thresholds)
            result.state='cover' if result.index==0 else 'attachment'
            result.barcode='FIRST' if result.index==0 else ''
            if result.index==0:
                self.gate.wait(10)
            return result
        with patch('arar.app.analyze_page',side_effect=analyze):
            self.app.analyze()
            self.pump_until(lambda:len(values)==1)
            self.app.settings.stamp_threshold=95
            self.app.settings.faint_blue_as_blue=False
            self.gate.set()
            self.pump_until(lambda:not self.app.busy)
        self.assertEqual(values,[{'stamp_threshold':.78,'scan_stamp_threshold':.68,
                                 'review_missing_stamp':True,
                                 'faint_blue_as_blue':True,'first_page':first,
                                 'separator_barcode':'','split':False} for first in (True,False)])

    def test_review_while_next_page_is_analyzing(self):
        entered=threading.Event()
        def analyze(result,cancel,**thresholds):
            if result.index==1:
                entered.set()
                self.gate.wait(10)
            result.state='review' if result.index==0 else 'attachment'
            result.barcode='AUTO' if result.index==0 else ''
            result.reason='Test incelemesi'
            return result
        with patch('arar.app.analyze_page',side_effect=analyze),patch('arar.app.messagebox.askyesno',return_value=True):
            self.app.analyze()
            self.pump_until(lambda:entered.is_set() and self.app.pages[0].state=='review')
            self.assertTrue(self.app.busy)
            self.app.page_tree.selection_set('1')
            self.root.update()
            self.assertEqual(str(self.app.cover_btn.cget('state')),'disabled')
            self.app.page_tree.selection_set('0')
            self.root.update()
            self.assertEqual(str(self.app.cover_btn.cget('state')),'normal')
            self.app.barcode_var.set('MANUAL')
            self.app.cover_btn.invoke()
            self.assertEqual(self.app.pages[0].number,'MANUAL')
            self.assertEqual(self.app.page_tree.item('0','values')[1],'✓ 1')
            self.assertEqual(str(self.app.export_btn.cget('state')),'disabled')
            self.gate.set()
            self.pump_until(lambda:not self.app.busy)
            self.assertEqual(self.app.pages[0].decision,'cover')
            self.assertEqual(str(self.app.export_btn.cget('state')),'normal')

    def test_late_results_keep_manual_choices_and_unsaved_draft(self):
        self.app.pages[0].state='review'
        self.app.pages[0].barcode='BEFORE'
        self.app.pages[0].decision='cover'
        self.app.pages[0].manual_barcode='MANUAL'
        self.app._refresh()
        self.root.update()
        entered=threading.Event()
        def analyze(result,cancel,**thresholds):
            if result.index==0:
                entered.set()
                self.gate.wait(10)
            result.state='review' if result.index==0 else 'attachment'
            result.barcode='AFTER' if result.index==0 else ''
            return result
        with patch('arar.app.analyze_page',side_effect=analyze),patch('arar.app.messagebox.askyesno',return_value=True):
            self.app.analyze()
            self.pump_until(entered.is_set)
            self.app.barcode_var.set('UNSAVED-DRAFT')
            self.gate.set()
            self.pump_until(lambda:not self.app.busy)
            self.assertEqual(self.app.pages[0].barcode,'AFTER')
            self.assertEqual(self.app.pages[0].decision,'cover')
            self.assertEqual(self.app.pages[0].number,'MANUAL')
            self.assertEqual(self.app.barcode_var.get(),'UNSAVED-DRAFT')

    def test_clear_removes_workspace_but_preserves_source(self):
        original=self.source.read_bytes()
        self.app.pages[0].decision='cover'
        self.app.pages[0].manual_barcode='MANUAL'
        self.app.clear_btn.invoke()
        self.root.update()
        self.assertFalse(self.app.pages)
        self.assertFalse(self.app.sources)
        self.assertFalse(self.app.page_tree.get_children())
        self.assertFalse(self.app.group_tree.get_children())
        self.assertIsNone(self.app.preview_data)
        self.assertEqual(self.app.barcode_var.get(),'')
        self.assertEqual(self.source.read_bytes(),original)
        self.assertEqual([label.cget('text') for label in self.app.stats],['0','0','0','0'])
        self.assertEqual(str(self.app.export_btn.cget('state')),'disabled')

    def test_cover_confirmation_can_be_enabled_or_disabled(self):
        page=self.app.pages[0]
        page.state='review'
        page.barcode='AUTO'
        self.app._refresh()
        self.root.update()
        for enabled,answer,decision in ((True,False,''),(True,True,'cover'),(False,False,'cover')):
            with self.subTest(enabled=enabled,answer=answer):
                page.decision=''
                page.manual_barcode=''
                self.app.settings.confirm_cover=enabled
                self.app.barcode_var.set('MANUAL')
                with patch('arar.app.messagebox.askyesno',return_value=answer) as confirm:
                    self.app.cover_btn.invoke()
                self.assertEqual(confirm.call_count,int(enabled))
                self.assertEqual(page.decision,decision)
                self.assertEqual(page.manual_barcode,'MANUAL' if decision else '')
        page.decision=''
        self.app.barcode_var.set('')
        with patch('arar.app.messagebox.askyesno') as confirm,patch('arar.app.messagebox.showwarning') as warning:
            self.app.cover_btn.invoke()
        confirm.assert_not_called()
        warning.assert_called_once()
        self.assertFalse(page.decision)

    def test_settings_checkbox_saves_and_reopens_with_chosen_value(self):
        with patch('arar.models.ROOT',Path(self.temp.name)):
            for enabled in (False,True):
                self.app.show_settings()
                self.root.update()
                dialog=next(widget for widget in self.root.winfo_children() if isinstance(widget,tk.Toplevel))
                checkbox=next(widget for widget in self.descendants(dialog)
                              if widget.winfo_class()=='TCheckbutton' and widget.cget('text')=='Kapak olarak işaretlerken onay sor')
                self.assertEqual(checkbox.instate(['selected']),not enabled)
                checkbox.invoke()
                save=next(widget for widget in self.descendants(dialog) if widget.winfo_class()=='TButton' and widget.cget('text')=='Ayarları kaydet')
                self.assertLessEqual(save.winfo_rooty()+save.winfo_height(),dialog.winfo_rooty()+dialog.winfo_height())
                save.invoke()
                self.root.update()
                self.assertFalse(dialog.winfo_exists())
                self.app.settings=Settings.load()
                self.assertEqual(self.app.settings.confirm_cover,enabled)

    def test_completion_notice_is_optional_and_not_shown_after_stop(self):
        for enabled,cancelled in ((True,False),(False,False),(True,True)):
            with self.subTest(enabled=enabled,cancelled=cancelled):
                self.app.settings.notify_analysis_done=enabled
                self.app.pages[0].state='review'
                self.app.pages[1].state='attachment'
                self.app._set_busy(True)
                self.app.events.put(('analysis_done',cancelled))
                with patch('arar.app.messagebox.showinfo') as notice:
                    self.pump_until(lambda:not self.app.busy)
                if enabled and not cancelled:
                    notice.assert_called_once()
                    self.assertEqual(notice.call_args.args[0],'Tarama bitti')
                    self.assertIn('İnceleme bekleyen sayfa: 1',notice.call_args.args[1])
                else:
                    notice.assert_not_called()

    def test_completion_notice_setting_is_saved(self):
        with patch('arar.models.ROOT',Path(self.temp.name)):
            for enabled in (True,False):
                self.app.show_settings()
                self.root.update()
                dialog=next(widget for widget in self.root.winfo_children() if isinstance(widget,tk.Toplevel))
                checkbox=next(widget for widget in self.descendants(dialog)
                              if widget.winfo_class()=='TCheckbutton' and widget.cget('text')=='Tarama bittiğinde uyarı göster')
                self.assertEqual(checkbox.instate(['selected']),not enabled)
                checkbox.invoke()
                save=next(widget for widget in self.descendants(dialog) if widget.winfo_class()=='TButton' and widget.cget('text')=='Ayarları kaydet')
                self.assertLessEqual(save.winfo_rooty()+save.winfo_height(),dialog.winfo_rooty()+dialog.winfo_height())
                save.invoke()
                self.root.update()
                self.app.settings=Settings.load()
                self.assertEqual(self.app.settings.notify_analysis_done,enabled)

    def test_confirmation_updates_original_page_if_selection_changes(self):
        self.app.pages[0].decision='cover'
        self.app.pages[0].manual_barcode='AUTO'
        entered=threading.Event()
        def analyze(result,cancel,**thresholds):
            if result.index==1:
                entered.set()
                self.gate.wait(10)
            result.state='review' if result.index==0 else 'attachment'
            result.barcode='AUTO' if result.index==0 else ''
            return result
        def confirm(*args,**kwargs):
            self.gate.set()
            self.pump_until(lambda:not self.app.busy)
            self.app.page_tree.selection_set('1')
            self.root.update()
            return True
        with patch('arar.app.analyze_page',side_effect=analyze),patch('arar.app.messagebox.askyesno',side_effect=confirm):
            self.app.analyze()
            self.pump_until(lambda:entered.is_set() and self.app.pages[0].state=='review')
            self.app.barcode_var.set('MANUAL')
            self.app.cover_btn.invoke()
            self.assertEqual(self.app.pages[0].number,'MANUAL')
            self.assertEqual(self.app.page_tree.item('0','values')[1],'✓ 1')
            self.assertFalse(self.app.pages[1].decision)

    def _three_page_source(self):
        source=Path(self.temp.name)/'three.pdf'
        writer=PdfWriter()
        for _ in range(3):
            writer.add_blank_page(width=595,height=842)
        with source.open('wb') as handle:
            writer.write(handle)
        self.app.pages=[PageResult(str(source),0,state='cover',barcode='A'),
                        PageResult(str(source),1,state='separator'),
                        PageResult(str(source),2,state='attachment')]
        self.app.sources=[str(source)]
        self.app._refresh()
        self.root.update()
        return source

    def test_separator_rows_follow_the_setting_and_are_never_saved(self):
        self._three_page_source()
        tree=self.app.page_tree
        self.assertEqual(tree.get_children(),('0','2'))
        self.assertIn('1 ayraç sayfası atlandı',self.app.group_hint.cget('text'))
        self.assertEqual(str(self.app.export_btn.cget('state')),'normal')
        with patch('arar.models.ROOT',Path(self.temp.name)):
            self.app.show_settings()
            self.root.update()
            dialog=next(widget for widget in self.root.winfo_children() if isinstance(widget,tk.Toplevel))
            tabs=next(widget for widget in dialog.winfo_children() if widget.winfo_class()=='TNotebook')
            tabs.select(5)
            self.root.update()
            general=dialog.nametowidget(tabs.tabs()[5])
            option=next(widget for widget in self.descendants(general) if widget.winfo_class()=='TCheckbutton'
                        and widget.cget('text')=='Ayraç sayfalarını sayfa listesinde ve önizlemede göster')
            self.assertFalse(option.instate(['selected']))
            for widget in general.winfo_children():
                self.assertLessEqual(widget.winfo_y()+widget.winfo_height(),general.winfo_height())
            option.invoke()
            next(widget for widget in self.descendants(dialog) if widget.winfo_class()=='TButton'
                 and widget.cget('text')=='Ayarları kaydet').invoke()
            self.root.update()
            self.assertTrue(Settings.load().show_separators)
        self.assertEqual(tree.get_children(),('0','1','2'))
        self.assertEqual(tree.item('1','tags'),('separator',))
        self.assertEqual(tree.item('1','values')[2],'Ayraç')
        tree.selection_set('1')
        self.root.update()
        self.assertEqual(self.app.selected,1)
        self.assertEqual(self.app.state_label.cget('text'),'Ayraç')
        archive=Path(self.temp.name)/'archive'
        self.app.settings.archive_dir=str(archive)
        with patch('arar.app.messagebox.showinfo'):
            self.app.export()
            self.pump_until(lambda:not self.app.busy)
        from pypdf import PdfReader
        saved=list(archive.rglob('*.pdf'))
        self.assertEqual([path.name for path in saved],['A_Kategori 1.pdf'])
        self.assertEqual(len(PdfReader(saved[0]).pages),2)

    def test_marking_a_page_as_separator_hides_it_and_keeps_it_out_of_documents(self):
        self.app.pages[0].state,self.app.pages[0].barcode='cover','A'
        self.app.pages[1].state='attachment'
        self.app._refresh()
        tree=self.app.page_tree
        tree.selection_set('1')
        self.root.update()
        self.app.separator_btn.invoke()
        self.root.update()
        self.assertEqual(self.app.pages[1].decision,'separator')
        self.assertEqual(tree.get_children(),('0',))
        self.assertEqual(self.app.selected,0)
        groups,unassigned=build_groups(self.app.pages)
        self.assertEqual(([len(group.pages) for group in groups],unassigned),([1],[]))
        self.app.settings.show_separators=True
        self.app._refresh()
        tree.selection_set('1')
        self.root.update()
        self.assertEqual(tree.item('1','values')[2],'Ayraç *')
        self.app.reset_btn.invoke()
        self.root.update()
        self.assertEqual(self.app.pages[1].effective_state,'attachment')
        self.assertEqual(len(build_groups(self.app.pages)[0][0].pages),2)

    def test_analysis_hides_detected_separators_and_checks_the_next_page_as_first(self):
        first_flags=[]
        def analyze(result,cancel,**kwargs):
            first_flags.append(kwargs['first_page'])
            result.state='separator' if result.index==0 else 'cover'
            result.barcode='' if result.index==0 else 'B'
            return result
        with patch('arar.app.analyze_page',side_effect=analyze):
            self.app.analyze()
            self.pump_until(lambda:not self.app.busy)
        self.assertEqual(first_flags,[True,True])
        self.assertEqual(self.app.page_tree.get_children(),('1',))
        self.assertEqual(self.app.selected,1)
        self.assertEqual([group.number for group in build_groups(self.app.pages)[0]],['B'])

    def duplicate_analysis(self,count=4):
        """Pages 0 and 1 are blue-stamped covers of RR-1; the rest follow."""
        self.load_documents(['']*count)
        def analyze(result,cancel,**kwargs):
            cover=result.index<2
            result.state='cover' if cover else 'attachment'
            result.barcode='RR-1' if cover else ''
            result.target_found=cover
            result.stamp='blue' if cover else 'none'
            return result
        return analyze

    def test_second_cover_stops_analysis_and_removing_it_continues(self):
        analyze=self.duplicate_analysis()
        asked=[]
        def ask(page,index):
            asked.append(index)
            self.assertTrue(self.app.page_tree.exists(str(index)))
            self.assertEqual(self.app.page_tree.selection(),(str(index),))
            # Analysis waits at the second cover: later pages are not analyzed yet.
            self.assertEqual([p.state for p in self.app.pages],['cover','review','pending','pending'])
            return 'remove'
        with patch('arar.app.analyze_page',side_effect=analyze), \
                patch.object(self.app,'_ask_duplicate',side_effect=ask), \
                patch('arar.app.messagebox.showinfo') as notice:
            self.app.analyze()
            self.pump_until(lambda:not self.app.busy and self.app.pages[-1].state!='pending')
        notice.assert_not_called()
        self.assertEqual(asked,[1])
        self.assertEqual([p.effective_state for p in self.app.pages],['cover','cancelled','attachment','attachment'])
        self.assertEqual(self.app.page_tree.item('1','values')[2],'İptal *')
        self.assertEqual(self.app.page_tree.item('1','tags'),('cancelled',))
        self.assertIn('1 iptal sayfası kaldırıldı',self.app.group_hint.cget('text'))
        groups,unassigned=build_groups(self.app.pages)
        self.assertEqual(([[p.index for p in g.pages] for g in groups],unassigned),([[0,2,3]],[]))
        archive=Path(self.temp.name)/'archive'
        self.app.settings.archive_dir=str(archive)
        with patch('arar.app.messagebox.showinfo'):
            self.app.export()
            self.pump_until(lambda:not self.app.busy)
        from pypdf import PdfReader
        saved=list(archive.rglob('*.pdf'))
        self.assertEqual([path.name for path in saved],['RR-1_Kategori 1.pdf'])
        self.assertEqual(len(PdfReader(saved[0]).pages),3)

    def test_deciding_later_goes_on_with_analysis_and_blocks_saving(self):
        # Covers RR-1 and RR-2 each arrive twice.
        self.load_documents(['']*6)
        numbers=['RR-1','RR-1','','RR-2','RR-2','']
        def analyze(result,cancel,**kwargs):
            number=numbers[result.index]
            result.state='cover' if number else 'attachment'
            result.barcode=number
            result.target_found=bool(number)
            result.stamp='blue' if number else 'none'
            return result
        asked=[]
        def ask(page,index):
            asked.append(index)
            return ''
        with patch('arar.app.analyze_page',side_effect=analyze), \
                patch.object(self.app,'_ask_duplicate',side_effect=ask):
            self.app.analyze()
            self.pump_until(lambda:not self.app.busy and self.app.pages[-1].state!='pending')
        # Each second cover is asked about once; an earlier "later" is not asked again.
        self.assertEqual(asked,[1,4])
        self.assertEqual([p.state for p in self.app.pages],
                         ['cover','review','attachment','cover','review','attachment'])
        self.assertEqual(str(self.app.export_btn.cget('state')),'disabled')
        self.assertIn('ikinci kez kapak',self.app.export_note.cget('text'))
        self.assertIn('ID 2, 5',self.app.export_note.cget('text'))
        # Deciding from the panel afterwards settles the documents.
        for row,button in (('1',self.app.attach_btn),('4',self.app.cancel_btn)):
            self.app.page_tree.selection_set(row)
            self.root.update()
            button.invoke()
        groups,unassigned=build_groups(self.app.pages)
        self.assertEqual(([[p.index for p in g.pages] for g in groups],unassigned),([[0,1,2],[3,5]],[]))
        self.assertEqual(str(self.app.export_btn.cget('state')),'normal')

    def test_automatic_setting_removes_without_asking(self):
        self.app.settings.duplicate_cover='remove'
        analyze=self.duplicate_analysis()
        with patch('arar.app.analyze_page',side_effect=analyze), \
                patch.object(self.app,'_ask_duplicate') as ask:
            self.app.analyze()
            self.pump_until(lambda:not self.app.busy)
        ask.assert_not_called()
        self.assertEqual([p.effective_state for p in self.app.pages],['cover','cancelled','attachment','attachment'])
        self.assertEqual(self.app.page_tree.item('1','values')[2],'İptal')
        self.app.page_tree.selection_set('1')
        self.root.update()
        self.assertIn('Ayar gereği kaldırıldı',self.app.reason_label.cget('text'))
        # The user can still keep it.
        self.app.attach_btn.invoke()
        self.assertEqual(len(build_groups(self.app.pages)[0][0].pages),4)

    def test_cancel_button_and_second_manual_cover_warning(self):
        self.app.pages[0].state,self.app.pages[0].barcode='cover','A'
        self.app.pages[1].state='attachment'
        self.app._refresh()
        self.app.page_tree.selection_set('1')
        self.root.update()
        self.app.barcode_var.set('A')
        with patch('arar.app.messagebox.askyesno',return_value=False) as question:
            self.app.cover_btn.invoke()
        self.assertIn('zaten var (ID 1)',question.call_args.args[1])
        self.assertEqual(self.app.pages[1].decision,'')
        self.app.cancel_btn.invoke()
        self.root.update()
        self.assertEqual(self.app.pages[1].decision,'cancelled')
        self.assertEqual(self.app.page_tree.get_children(),('0','1'))
        self.assertEqual([len(g.pages) for g in build_groups(self.app.pages)[0]],[1])

    def test_opening_a_scan_with_a_second_cover_asks_about_it(self):
        source=Path(self.pdf('scan.pdf',3))
        stat=source.stat()
        store=self.app.scan_store
        job_id=store.enqueue(source,'Tarama_1',(stat.st_size,stat.st_mtime_ns),'Kategori 1')
        job=store.get(job_id)
        pages=[PageResult(job['snapshot'],0,state='cover',barcode='RR-1',target_found=True,stamp='blue'),
               PageResult(job['snapshot'],1,state='review',barcode='RR-1',target_found=True,stamp='blue',
                          duplicate_cover=True),
               PageResult(job['snapshot'],2,state='attachment')]
        store.update(job_id,status='review',pages=encode_pages(pages))
        self.app.pages=[]
        self.app._refresh()
        with patch.object(self.app,'_ask_duplicate',return_value='keep') as ask:
            self.app.open_scan(automatic=True)
        ask.assert_called_once()
        self.assertEqual(self.app.pages[1].decision,'attachment')
        self.assertEqual(self.app._export_problem(),'')

    def test_duplicate_cover_setting_is_offered_and_saved(self):
        with patch('arar.models.ROOT',Path(self.temp.name)):
            self.app.show_settings()
            self.root.update()
            dialog=next(widget for widget in self.root.winfo_children() if isinstance(widget,tk.Toplevel))
            notebook=next(widget for widget in dialog.winfo_children() if widget.winfo_class()=='TNotebook')
            notebook.select(2)
            self.root.update()
            decisions=dialog.nametowidget(notebook.tabs()[2])
            options={widget.cget('text'):widget for widget in self.descendants(decisions)
                     if widget.winfo_class()=='TRadiobutton'}
            self.assertTrue(options['Her seferinde uyar ve sor'].instate(['selected']))
            for widget in decisions.winfo_children():
                self.assertLessEqual(widget.winfo_y()+widget.winfo_height(),decisions.winfo_height())
            options['Otomatik kaldır (belgelere eklenmez, kaydedilmez)'].invoke()
            next(widget for widget in self.descendants(dialog) if widget.winfo_class()=='TButton'
                 and widget.cget('text')=='Ayarları kaydet').invoke()
            self.root.update()
            self.assertEqual(Settings.load().duplicate_cover,'remove')
        self.assertEqual(self.app.settings.duplicate_cover,'remove')

    def test_duplicate_dialog_returns_the_chosen_button(self):
        page=PageResult(str(self.source),1,state='review',barcode='RR-1',duplicate_cover=True)
        for text,expected in (('Sayfayı kaldır','remove'),('Devam sayfası olarak tut','keep'),('Sonra karar ver','')):
            with self.subTest(text):
                def press():
                    dialog=next(widget for widget in self.root.winfo_children() if isinstance(widget,tk.Toplevel))
                    self.assertEqual(dialog.title(),'Aynı barkodlu ikinci kapak')
                    labels=' '.join(widget.cget('text') for widget in self.descendants(dialog)
                                    if widget.winfo_class()=='Label')
                    self.assertIn('RR-1',labels)
                    self.assertIn('ID 2',labels)
                    next(widget for widget in self.descendants(dialog) if widget.winfo_class()=='TButton'
                         and widget.cget('text')==text).invoke()
                self.root.after(50,press)
                self.assertEqual(self.app._ask_duplicate(page,1),expected)

    def test_duplicate_dialog_opens_in_the_middle_of_the_window(self):
        self.root.geometry('900x700+40+60')
        self.root.update()
        page=PageResult(str(self.source),1,state='review',barcode='RR-1',duplicate_cover=True)
        centre=[]
        def press():
            dialog=next(widget for widget in self.root.winfo_children() if isinstance(widget,tk.Toplevel))
            dialog.update()
            centre.append((dialog.winfo_rootx()+dialog.winfo_width()//2,dialog.winfo_rooty()+dialog.winfo_height()//2))
            next(widget for widget in self.descendants(dialog) if widget.winfo_class()=='TButton'
                 and widget.cget('text')=='Sonra karar ver').invoke()
        self.root.after(100,press)
        self.app._ask_duplicate(page,1)
        window=(self.root.winfo_rootx()+self.root.winfo_width()//2,self.root.winfo_rooty()+self.root.winfo_height()//2)
        self.assertLessEqual(abs(centre[0][0]-window[0]),40)
        self.assertLessEqual(abs(centre[0][1]-window[1]),40)

    def continuation_analysis(self,plan):
        """plan[i]: (state, barcode, stamp) that analysis gives page i."""
        self.load_documents(['']*len(plan))
        def analyze(result,cancel,**kwargs):
            result.state,result.barcode,result.stamp=plan[result.index]
            result.target_found=bool(result.barcode)
            return result
        return analyze

    def test_two_page_cover_is_shown_as_cover_continuation_and_saved_together(self):
        self.app.settings.pause_on_cover_or_review=True
        analyze=self.continuation_analysis([('cover','A','blue'),('review','A','none'),('attachment','',''),
                                            ('cover','B','blue'),('review','B','black'),('attachment','','')])
        with patch('arar.app.analyze_page',side_effect=analyze), \
                patch('arar.app.messagebox.showinfo') as notice:
            self.app.analyze()
            self.pump_until(lambda:not self.app.busy)
        # A cover's further page is neither a page to review nor a new document:
        # the only stop is at cover B after a following page.
        self.assertEqual([p.effective_state for p in self.app.pages],
                         ['cover','cover_continued','attachment','cover','pending','pending'])
        notice.assert_called_once()
        self.assertEqual(self.app.page_tree.item('1','values')[2],'Kapak devamı')
        self.assertEqual(self.app.page_tree.item('1','tags'),('cover_continued',))
        self.assertTrue(self.app.page_tree.item('1','values')[1].startswith('✓'))
        with patch('arar.app.analyze_page',side_effect=analyze), \
                patch('arar.app.messagebox.showinfo'):
            self.app.continue_analysis()
            self.pump_until(lambda:not self.app.busy)
        self.assertEqual(self.app.pages[4].effective_state,'cover_continued')
        archive=Path(self.temp.name)/'archive'
        self.app.settings.archive_dir=str(archive)
        with patch('arar.app.messagebox.showinfo'):
            self.app.export()
            self.pump_until(lambda:not self.app.busy)
        from pypdf import PdfReader
        saved={path.name:len(PdfReader(path).pages) for path in archive.rglob('*.pdf')}
        self.assertEqual(saved,{'A_Kategori 1.pdf':3,'B_Kategori 1.pdf':3})

    def test_saving_during_a_stop_keeps_a_cover_and_its_further_page_together(self):
        self.app.settings.pause_on_cover_or_review=True
        # A's further page keeps A and B adjacent covers sharing the following page.
        analyze=self.continuation_analysis([('cover','A','blue'),('review','A','none'),('cover','B','blue'),
                                            ('attachment','',''),('cover','C','blue'),('attachment','','')])
        with patch('arar.app.analyze_page',side_effect=analyze), \
                patch('arar.app.messagebox.showinfo'):
            self.app.analyze()
            self.pump_until(lambda:not self.app.busy)
        self.assertEqual(self.app.pages[5].state,'pending')
        self.assertEqual(self.app._export_pages(),self.app.pages[:4])
        groups,_=build_groups(self.app._export_pages())
        self.assertEqual([[p.index for p in g.pages] for g in groups],[[0,1,3],[2,3]])

    def test_marking_a_page_as_cover_continuation(self):
        self.app.pages[0].state,self.app.pages[0].barcode='cover','A'
        self.app.pages[1].state='review'
        self.app._refresh()
        tree=self.app.page_tree
        tree.selection_set('0')
        self.root.update()
        with patch('arar.app.messagebox.showwarning') as warning:
            self.app.cover_continued_btn.invoke()
        warning.assert_called_once()
        self.assertEqual(self.app.pages[0].decision,'')
        tree.selection_set('1')
        self.root.update()
        self.app.cover_continued_btn.invoke()
        self.root.update()
        self.assertEqual(self.app.pages[1].decision,'cover_continued')
        self.assertEqual(tree.item('1','values')[2],'Kapak devamı *')
        self.assertEqual(self.app.state_label.cget('text'),'Kapak devamı • Onaylandı')
        groups,unassigned=build_groups(self.app.pages)
        self.assertEqual(([len(g.pages) for g in groups],unassigned),([2],[]))
        self.assertEqual(self.app._export_problem(),'')
