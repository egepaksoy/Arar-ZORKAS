# Arar — Geliştiren: ZORKAS A.Ş.
"""Turkish, native desktop interface. No browser, server, or network client."""
from pathlib import Path
from collections import OrderedDict
from dataclasses import replace
from datetime import datetime
import queue
import re
import sys
import threading
import uuid
import webbrowser
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from PIL import Image, ImageTk
from . import __version__
from .models import (COVER_STATES, SKIPPED_STATES, Settings, check_categories, apply_cover_continuation_rule, apply_duplicate_rule,
                     apply_stamp_rule, build_groups, previous_page)
from .detection import analyze_page, list_pages, render_page
from .offline import local_path
from .parallel import PageReader, shutdown
from .scanning import (CATEGORY_MISSING, ScanStore, ScanWorker, approval_problem, archive_approved, archive_committed, decode_pages,
                       encode_pages, reserve_archive, write_archive)

ICONS=Path(__file__).resolve().parent.parent/'assets'/'icons'
HELP_URL='https://zorkas.com'
BG='#f3f6fb'
WHITE='#ffffff'
NAVY='#12263f'
TEXT='#172b45'
MUTED='#64758a'
LINE='#e1e7ef'
TEAL='#087f8c'
AMBER='#aa6910'
GREEN='#16803d'
RED='#c62828'
BLUE='#1f66c1'
STATE_LABELS={'pending':'Bekliyor','cover':'Kapak','cover_continued':'Kapak devamı','attachment':'Devam',
              'review':'İncele','separator':'Ayraç','cancelled':'İptal'}
STAMP_LABELS={'none':'Bulunamadı','blue':'Mavi mühür','black':'Siyah mühür',
              'faint':'Soluk / renksiz mühür','mixed':'Birden fazla mühür türü'}


class ArarApp:
    def __init__(self,root):
        self.root=root
        self.settings=Settings.load()
        self.pages=[]
        self.sources=[]
        self.events=queue.Queue()
        self.scan_store=ScanStore()
        self.scan_store.recover()
        self.scan_store.migrate_input_labels(self.settings)
        self.scan_worker=ScanWorker(self.scan_store,self.events,replace(self.settings))
        self.scan_job_id=None
        self.scan_ids=[]
        self.scan_problems={}
        self.manual_category=''     # chosen for PDFs added by hand; kept until changed
        self.category_var=tk.StringVar()
        self.incoming_var=tk.StringVar()   # category given to automatic scans as they arrive
        self.scans_open=True
        self.scan_note=tk.StringVar()
        self.scan_progress={}
        self.scan_auto_open=True
        self.watch_error=''
        self.tick_failed=False
        self.watch_var=tk.StringVar()
        self.cancel=threading.Event()
        self.resume=threading.Event()
        self.busy=False
        self.operation=None
        self.review_during_analysis=False
        self.inspected_key=None
        self.inspected_number=''
        self.closing=False
        self.saved_part=None
        self.selected=None
        self.page_sort_column=None
        self.page_sort_reverse=False
        self.preview_generation=0
        self.preview_min_generation=0
        self.preview_cache=OrderedDict()
        self.preview_data=None
        self.preview_zoom=1.0
        self.preview_layout=None
        self.zoom_var=tk.StringVar(value='100%')
        self.photo=None
        self.debounce=None
        self.barcode_var=tk.StringVar()
        self.status_var=tk.StringVar(value='PDF ekleyerek başlayın. Tüm işlemler bu bilgisayarda yapılır.')
        self.root.title('Arar • Belge ayırma')
        width=min(1440,max(1120,self.root.winfo_screenwidth()-80))
        height=min(930,max(760,self.root.winfo_screenheight()-120))
        x=max(0,(self.root.winfo_screenwidth()-width)//2)
        y=max(0,(self.root.winfo_screenheight()-height)//2-20)
        self.root.geometry(f'{width}x{height}+{x}+{y}')
        self.root.minsize(1120,760)
        self.root.configure(bg=BG)
        self.root.protocol('WM_DELETE_WINDOW',self.close)
        self._styles()
        self._load_icons()
        self._layout()
        self._refresh()
        self.poll_after=self.root.after(80,self._poll)
        self.scan_after=self.root.after(300,self._scan_tick)

    def _load_icons(self):
        """Window icon and header logo; a missing file never stops the application."""
        self.logo=None
        try:
            with Image.open(ICONS/'logo.png') as image:
                logo=image.convert('RGBA')
            self.window_icon=ImageTk.PhotoImage(logo,master=self.root)
            logo.thumbnail((56,56),Image.LANCZOS)
            self.logo=ImageTk.PhotoImage(logo,master=self.root)
            if sys.platform=='win32':
                self.root.iconbitmap(default=str(ICONS/'arar.ico'))     # dialogs inherit it
            else:
                self.root.iconphoto(True,self.window_icon)
        except (OSError,tk.TclError):
            pass

    def _styles(self):
        style=ttk.Style(self.root)
        style.theme_use('clam')
        style.configure('.',font=('Segoe UI',10))
        style.configure('Treeview',background=WHITE,fieldbackground=WHITE,
                        foreground=TEXT,rowheight=32,borderwidth=0)
        style.configure('Treeview.Heading',background='#eef3f9',foreground=MUTED,
                        font=('Segoe UI',9,'bold'),padding=(6,9),relief='flat')
        style.map('Treeview',background=[('selected','#d9eef0')],foreground=[('disabled',MUTED)])
        style.configure('TButton',background=WHITE,foreground=TEXT,padding=(13,9),borderwidth=1)
        style.map('TButton',background=[('active','#e7eef6'),('disabled','#f0f2f5')],
                  foreground=[('disabled','#96a0ad')])
        style.configure('Primary.TButton',background=TEAL,foreground=WHITE,borderwidth=0,
                        font=('Segoe UI',10,'bold'))
        style.map('Primary.TButton',background=[('active','#066a75'),('disabled','#9bbec2')],
                  foreground=[('disabled',WHITE)])
        # Scan controls: blue continues, red stops; same shape as Primary.
        for name,color,active,disabled in (('Blue',BLUE,'#17519b','#a8c2e4'),('Danger',RED,'#a31f1f','#e5b1b1')):
            style.configure(name+'.TButton',background=color,foreground=WHITE,borderwidth=0,
                            font=('Segoe UI',10,'bold'))
            style.map(name+'.TButton',background=[('active',active),('disabled',disabled)],
                      foreground=[('disabled',WHITE)])
        style.configure('Compact.TButton',font=('Segoe UI',9),padding=(6,8))
        style.configure('TCheckbutton',background=WHITE,foreground=TEXT)
        style.configure('TRadiobutton',background=WHITE,foreground=TEXT)
        style.configure('TEntry',padding=8,fieldbackground=WHITE)
        style.configure('TCombobox',padding=6,fieldbackground=WHITE,background=WHITE,foreground=TEXT)
        style.map('TCombobox',fieldbackground=[('disabled','#f0f2f5'),('readonly',WHITE)],
                  foreground=[('disabled','#96a0ad')],selectbackground=[('readonly',WHITE)],
                  selectforeground=[('readonly',TEXT)])
        style.configure('Horizontal.TProgressbar',background=TEAL,troughcolor=LINE,borderwidth=0)

    def label(self,parent,text,*,size=10,bold=False,color=TEXT,bg=WHITE,**kwargs):
        return tk.Label(parent,text=text,font=('Segoe UI',size,'bold' if bold else 'normal'),
                        fg=color,bg=bg,**kwargs)

    def _layout(self):
        self.root.grid_columnconfigure(0,weight=1)
        self.root.grid_rowconfigure(2,weight=1)

        toolbar=tk.Frame(self.root,bg=BG)
        toolbar.grid(row=0,column=0,sticky='ew',padx=24,pady=(20,14))
        toolbar.grid_columnconfigure(0,weight=1)
        brand=tk.Frame(toolbar,bg=BG)
        brand.grid(row=0,column=0,rowspan=2,sticky='w')
        if self.logo is not None:
            tk.Label(brand,image=self.logo,bg=BG).grid(row=0,column=0,rowspan=2,padx=(0,14))
        self.label(brand,'Arar',size=21,bold=True,bg=BG).grid(row=0,column=1,sticky='sw')
        self.label(brand,'Belge ayırma',color=MUTED,bg=BG).grid(row=1,column=1,sticky='nw')
        controls=tk.Frame(toolbar,bg=BG)
        controls.grid(row=0,column=1,rowspan=2)
        self.add_btn=ttk.Button(controls,text='+ PDF ekle',command=self.add_files)
        self.add_btn.pack(side='left',padx=4)
        self.example_btn=ttk.Button(controls,text='Örnekleri aç',command=self.add_examples)
        self.example_btn.pack(side='left',padx=4)
        self.analyze_btn=ttk.Button(controls,text='Analizi başlat',style='Primary.TButton',command=self.analyze)
        self.analyze_btn.pack(side='left',padx=4)
        self.stop_btn=ttk.Button(controls,text='Taramayı durdur',style='Danger.TButton',command=self.stop,state='disabled')
        self.stop_btn.pack(side='left',padx=4)
        self.continue_btn=ttk.Button(controls,text='Taramaya devam et',style='Blue.TButton',command=self.continue_analysis,state='disabled')
        self.continue_btn.pack(side='left',padx=4)
        self.settings_btn=ttk.Button(controls,text='Ayarlar',command=self.show_settings)
        self.settings_btn.pack(side='left',padx=(12,4))
        self.help_btn=ttk.Button(controls,text='Yardım',command=self.open_help)
        self.help_btn.pack(side='left',padx=(4,0))

        scans=tk.Frame(toolbar,bg=WHITE,highlightbackground=LINE,highlightthickness=1)
        scans.grid(row=2,column=0,columnspan=2,sticky='ew',pady=(12,0))
        scans.grid_columnconfigure(0,weight=1)
        header=tk.Frame(scans,bg=WHITE,cursor='hand2')
        header.grid(row=0,column=0,sticky='ew')
        self.scan_arrow=self.label(header,'▾',size=12,bold=True,color=MUTED,cursor='hand2')
        self.scan_arrow.pack(side='left',padx=(14,6),pady=(6,4))
        title=self.label(header,'OTOMATİK TARAMALAR',size=9,bold=True,color=MUTED,cursor='hand2')
        title.pack(side='left',pady=(10,8))
        self.scan_summary=self.label(header,'',size=9,color=MUTED,cursor='hand2')
        self.scan_summary.pack(side='left',padx=14,pady=(10,8))
        for widget in (header,self.scan_arrow,title,self.scan_summary):
            widget.bind('<Button-1>',self._toggle_scans)
        self.incoming_box=ttk.Combobox(header,textvariable=self.incoming_var,state='readonly',width=22,font=('Segoe UI',9))
        self.incoming_box.pack(side='right',padx=(6,12),pady=(6,4))
        self.incoming_box.bind('<<ComboboxSelected>>',self._incoming_selected)
        self.incoming_box.bind('<MouseWheel>',lambda event:'break')
        self.incoming_label=self.label(header,'Gelen taramaların kategorisi',size=9,bold=True)
        self.incoming_label.pack(side='right',pady=(6,4))
        self.scan_body=tk.Frame(scans,bg=WHITE)
        self.scan_body.grid(row=1,column=0,sticky='ew')
        self.scan_body.grid_columnconfigure(0,weight=1)
        scan_table=tk.Frame(self.scan_body,bg=WHITE)
        scan_table.grid(row=0,column=0,sticky='ew',padx=(10,0),pady=(0,4))
        scan_table.grid_columnconfigure(0,weight=1)
        self.scan_tree=ttk.Treeview(scan_table,columns=('label','file','category','state','progress','save','added'),
                                    show='headings',height=4,selectmode='extended')
        for key,title_text,width,stretch in (('label','Tarama',68,False),('file','Dosya',122,True),
                                             ('category','Kategori',105,False),
                                             ('state','Durum',102,False),('progress','İlerleme',226,False),
                                             ('save','Kayıt',120,False),('added','Eklenme',75,False)):
            self.scan_tree.heading(key,text=title_text)
            self.scan_tree.column(key,width=width,minwidth=60,stretch=stretch,anchor='w')
        self.scan_tree.grid(row=0,column=0,sticky='ew')
        scan_scroll=ttk.Scrollbar(scan_table,orient='vertical',command=self.scan_tree.yview)
        scan_scroll.grid(row=0,column=1,sticky='ns')
        self.scan_tree.configure(yscrollcommand=scan_scroll.set)
        for state,color,background in (('queued',MUTED,WHITE),('analyzing',AMBER,'#fff6e5'),
                                       ('review',GREEN,'#edf8f0'),('error',RED,'#fff0f0'),
                                       ('exporting',AMBER,'#fff6e5')):
            self.scan_tree.tag_configure(state,foreground=color,background=background)
        self.scan_empty=tk.Label(scan_table,text='Bekleyen otomatik tarama yok',font=('Segoe UI',10),
                                 fg=MUTED,bg=WHITE)
        self.scan_tree.bind('<Double-1>',lambda event:self.open_scan())
        self.scan_tree.bind('<Return>',lambda event:self.open_scan())
        self.scan_tree.bind('<Control-a>',lambda event:(self.scan_tree.selection_set(self.scan_ids),'break')[1])
        self.scan_tree.bind('<<TreeviewSelect>>',lambda event:self._update_scan_note())
        self.scan_note_label=tk.Label(self.scan_body,textvariable=self.scan_note,font=('Segoe UI',9),fg=MUTED,bg=WHITE,
                                      anchor='w',justify='left',wraplength=900)
        self.scan_note_label.grid(row=1,column=0,sticky='ew',padx=14,pady=(0,10))
        self.scan_body.bind('<Configure>',lambda event:self.scan_note_label.configure(wraplength=max(300,event.width-260)))
        scan_buttons=tk.Frame(self.scan_body,bg=WHITE)
        scan_buttons.grid(row=0,column=1,rowspan=2,sticky='n',padx=12,pady=(0,10))
        self.scan_open_btn=ttk.Button(scan_buttons,text='Taramayı incele',style='Compact.TButton',command=self.open_scan)
        self.scan_open_btn.pack(fill='x',pady=(0,5))
        self.scan_approve_btn=ttk.Button(scan_buttons,text='Seçilenleri onayla ve kaydet',style='Primary.TButton',
                                         command=self.approve_selected_scans)
        self.scan_approve_btn.pack(fill='x',pady=(0,5))
        self.scan_category_box=ttk.Combobox(scan_buttons,state='readonly',font=('Segoe UI',9))
        self.scan_category_box.set('Kategori ver…')
        self.scan_category_box.pack(fill='x',pady=(0,5))
        self.scan_category_box.bind('<<ComboboxSelected>>',self._scan_category_selected)
        self.scan_category_box.bind('<MouseWheel>',lambda event:'break')
        self.scan_remove_btn=ttk.Button(scan_buttons,text='Listeden kaldır',style='Compact.TButton',command=self.remove_scan)
        self.scan_remove_btn.pack(fill='x',pady=(0,5))
        self.scan_clear_btn=ttk.Button(scan_buttons,text='Listeyi temizle',style='Compact.TButton',
                                       command=lambda:self.remove_scan(clear_all=True))
        self.scan_clear_btn.pack(fill='x')
        below=tk.Frame(toolbar,bg=BG)
        below.grid(row=3,column=0,columnspan=2,sticky='ew',pady=(8,0))
        below.grid_columnconfigure(0,weight=1)
        tk.Label(below,textvariable=self.watch_var,font=('Segoe UI',9),fg=MUTED,bg=BG,
                 wraplength=640,justify='left').grid(row=0,column=0,sticky='w')
        self.category_label=self.label(below,'',size=10,bold=True,bg=BG)
        self.category_label.grid(row=0,column=1,padx=(12,8))
        self.category_box=ttk.Combobox(below,textvariable=self.category_var,state='readonly',width=28,
                                       font=('Segoe UI',10))
        self.category_box.grid(row=0,column=2)
        self.category_box.bind('<<ComboboxSelected>>',self._category_selected)
        # The wheel would silently change the category while scrolling past it.
        self.category_box.bind('<MouseWheel>',lambda event:'break')
        self._show_category()

        stats=tk.Frame(self.root,bg=BG)
        stats.grid(row=1,column=0,sticky='ew',padx=24,pady=(0,16))
        self.stats=[]
        for i,(title,subtitle,color) in enumerate([
            ('TOPLAM SAYFA','İçe aktarılan PDF sayfaları',TEXT),
            ('KAPAK SAYFASI','Belge başlangıcı olarak seçilen',TEAL),
            ('İNCELEME BEKLİYOR','Kullanıcı kararı gereken sayfalar',AMBER),
            ('OLUŞACAK BELGE','Kayıt öncesi belge grupları',TEXT)]):
            stats.grid_columnconfigure(i,weight=1,uniform='stats')
            card=tk.Frame(stats,bg=WHITE,highlightbackground=LINE,highlightthickness=1)
            card.grid(row=0,column=i,sticky='ew',padx=(0 if i==0 else 8,0))
            self.label(card,title,size=9,bold=True,color=MUTED).pack(anchor='w',padx=16,pady=(12,0))
            number=self.label(card,'0',size=25,bold=True,color=color)
            number.pack(anchor='w',padx=16)
            self.label(card,subtitle,size=9,color=MUTED).pack(anchor='w',padx=16,pady=(0,12))
            self.stats.append(number)

        body=tk.Frame(self.root,bg=BG)
        body.grid(row=2,column=0,sticky='nsew',padx=24,pady=(0,16))
        body.grid_rowconfigure(0,weight=1)
        body.grid_columnconfigure(1,weight=1)
        left=tk.Frame(body,bg=WHITE,width=264,highlightbackground=LINE,highlightthickness=1)
        left.grid(row=0,column=0,sticky='nsew',padx=(0,12))
        left.grid_propagate(False)
        left.grid_columnconfigure(0,weight=1)
        left.grid_rowconfigure(4,weight=1)
        self.label(left,'KAYNAK DOSYALAR',size=9,bold=True,color=MUTED).grid(row=0,column=0,sticky='w',padx=14,pady=(14,8))
        self.source_list=tk.Listbox(left,height=4,font=('Segoe UI',9),bg=WHITE,fg=TEXT,
                                   selectbackground='#d9eef0',selectforeground=NAVY,
                                   borderwidth=0,highlightthickness=0,exportselection=False,selectmode='extended')
        self.source_list.grid(row=1,column=0,sticky='ew',padx=12)
        self.source_list.bind('<<ListboxSelect>>',self._source_selected)
        file_actions=tk.Frame(left,bg=WHITE)
        file_actions.grid(row=2,column=0,sticky='ew',padx=12,pady=(6,10))
        self.remove_btn=ttk.Button(file_actions,text='Seçilenleri kaldır',style='Compact.TButton',command=self.remove_source)
        self.remove_btn.pack(side='left')
        self.clear_btn=ttk.Button(file_actions,text='Dosyaları temizle',style='Compact.TButton',command=self.clear_files)
        self.clear_btn.pack(side='left',padx=(6,0))
        self.label(left,'SAYFALAR',size=9,bold=True,color=MUTED).grid(row=3,column=0,sticky='w',padx=14,pady=(4,8))
        table_frame=tk.Frame(left,bg=WHITE)
        table_frame.grid(row=4,column=0,sticky='nsew',padx=8,pady=(0,8))
        table_frame.grid_rowconfigure(0,weight=1)
        table_frame.grid_columnconfigure(0,weight=1)
        self.page_tree=ttk.Treeview(table_frame,columns=('id','page','state','number'),show='headings',selectmode='browse')
        for key,title,width in [('id','ID',38),('page','Sayfa',50),('state','Durum',68),('number','Barkod',95)]:
            self.page_tree.heading(key,text=title,command=lambda column=key:self.sort_pages(column))
            self.page_tree.column(key,width=width,minwidth=40,stretch=key=='number',anchor='w')
        self.page_tree.grid(row=0,column=0,sticky='nsew')
        scroll=ttk.Scrollbar(table_frame,orient='vertical',command=self.page_tree.yview)
        scroll.grid(row=0,column=1,sticky='ns')
        self.page_tree.configure(yscrollcommand=scroll.set)
        self.page_tree.tag_configure('cover',foreground=GREEN,background='#edf8f0')
        self.page_tree.tag_configure('cover_continued',foreground=GREEN,background='#edf8f0')
        self.page_tree.tag_configure('attachment',foreground=GREEN,background='#edf8f0')
        self.page_tree.tag_configure('review',foreground=RED,background='#fff0f0')
        self.page_tree.tag_configure('pending',foreground=MUTED)
        self.page_tree.tag_configure('separator',foreground=MUTED,background='#eef1f5')
        self.page_tree.tag_configure('cancelled',foreground=MUTED,background='#f6eeee')
        self.page_tree.bind('<<TreeviewSelect>>',self._page_selected)

        center=tk.Frame(body,bg=WHITE,highlightbackground=LINE,highlightthickness=1)
        center.grid(row=0,column=1,sticky='nsew')
        center.grid_rowconfigure(2,weight=1)
        center.grid_columnconfigure(0,weight=1)
        self.preview_title=self.label(center,'Sayfa önizlemesi',bold=True,anchor='w')
        self.preview_title.grid(row=0,column=0,sticky='ew',padx=16,pady=12)
        zoom_bar=tk.Frame(center,bg=WHITE)
        zoom_bar.grid(row=1,column=0,sticky='ew',padx=12,pady=(0,8))
        self.zoom_out_btn=ttk.Button(zoom_bar,text='−',width=3,command=lambda:self.change_zoom(self.preview_zoom/1.25))
        self.zoom_out_btn.pack(side='left')
        tk.Label(zoom_bar,textvariable=self.zoom_var,width=6,font=('Segoe UI',10),fg=TEXT,bg=WHITE).pack(side='left',padx=2)
        self.zoom_in_btn=ttk.Button(zoom_bar,text='+',width=3,command=lambda:self.change_zoom(self.preview_zoom*1.25))
        self.zoom_in_btn.pack(side='left')
        self.zoom_fit_btn=ttk.Button(zoom_bar,text='Sayfaya sığdır',command=self.fit_preview)
        self.zoom_fit_btn.pack(side='left',padx=8)
        self.label(zoom_bar,'Ctrl + tekerlek',size=9,color=MUTED).pack(side='right')
        viewport=tk.Frame(center,bg='#dce4ee')
        viewport.grid(row=2,column=0,sticky='nsew')
        viewport.grid_rowconfigure(0,weight=1)
        viewport.grid_columnconfigure(0,weight=1)
        self.canvas=tk.Canvas(viewport,bg='#dce4ee',highlightthickness=0)
        self.canvas.grid(row=0,column=0,sticky='nsew')
        vertical=ttk.Scrollbar(viewport,orient='vertical',command=self.canvas.yview)
        vertical.grid(row=0,column=1,sticky='ns')
        horizontal=ttk.Scrollbar(viewport,orient='horizontal',command=self.canvas.xview)
        horizontal.grid(row=1,column=0,sticky='ew')
        self.canvas.configure(xscrollcommand=horizontal.set,yscrollcommand=vertical.set)
        self.canvas.bind('<Configure>',self._resize_preview)
        self.canvas.bind('<MouseWheel>',self._preview_wheel)
        self.canvas.bind('<ButtonPress-1>',lambda event:self.canvas.scan_mark(event.x,event.y))
        self.canvas.bind('<B1-Motion>',lambda event:self.canvas.scan_dragto(event.x,event.y,gain=1))
        legend=tk.Frame(center,bg=WHITE)
        legend.grid(row=3,column=0,sticky='ew',padx=16,pady=10)
        self.label(legend,'■ Barkod',size=9,color=TEAL).pack(side='left',padx=(0,12))
        self.label(legend,'■ Mavi mühür',size=9,color='#276ac4').pack(side='left',padx=(0,12))
        self.label(legend,'■ İncelenecek mühür',size=9,color=AMBER).pack(side='left')

        right_outer=tk.Frame(body,bg=WHITE,width=310,highlightbackground=LINE,highlightthickness=1)
        right_outer.grid(row=0,column=2,sticky='nsew',padx=(12,0))
        right_outer.grid_propagate(False)
        right_outer.grid_rowconfigure(0,weight=1)
        right_outer.grid_columnconfigure(0,weight=1)
        self.inspector_panel=right_outer
        self.inspector_canvas=tk.Canvas(right_outer,bg=WHITE,highlightthickness=0)
        self.inspector_canvas.grid(row=0,column=0,sticky='nsew')
        inspector_scroll=ttk.Scrollbar(right_outer,orient='vertical',command=self.inspector_canvas.yview)
        inspector_scroll.grid(row=0,column=1,sticky='ns')
        self.inspector_canvas.configure(yscrollcommand=inspector_scroll.set)
        right=tk.Frame(self.inspector_canvas,bg=WHITE)
        inspector_window=self.inspector_canvas.create_window(0,0,window=right,anchor='nw')
        right.bind('<Configure>',lambda e:self.inspector_canvas.configure(scrollregion=self.inspector_canvas.bbox('all')))
        self.inspector_canvas.bind('<Configure>',lambda e:self.inspector_canvas.itemconfigure(inspector_window,width=e.width))
        self.root.bind_all('<MouseWheel>',self._scroll_inspector,add='+')
        right.grid_columnconfigure(0,weight=1)
        self.label(right,'SAYFA KARARI',size=9,bold=True,color=MUTED).grid(row=0,column=0,sticky='w',padx=16,pady=(16,10))
        self.state_label=self.label(right,'Sayfa seçin',size=16,bold=True,anchor='w')
        self.state_label.grid(row=1,column=0,sticky='ew',padx=16)
        self.reason_label=self.label(right,'Analiz sonucu ve kullanıcı kararları burada görünür.',
                                     color=MUTED,anchor='nw',justify='left',wraplength=254)
        self.reason_label.grid(row=2,column=0,sticky='ew',padx=16,pady=(8,14))
        info=tk.Frame(right,bg=WHITE)
        info.grid(row=3,column=0,sticky='ew',padx=16)
        self.label(info,'MÜHÜR',size=9,bold=True,color=MUTED).pack(anchor='w')
        self.stamp_label=self.label(info,'—',bold=True)
        self.stamp_label.pack(anchor='w',pady=(3,12))
        self.label(info,'RECEIVING REPORT NO',size=9,bold=True,color=MUTED).pack(anchor='w')
        self.barcode_entry=ttk.Entry(info,textvariable=self.barcode_var)
        self.barcode_entry.bind('<KeyRelease>',self._review_interaction)
        self.barcode_entry.pack(fill='x',pady=(6,3))
        self.label(info,'Gerekirse barkodu elle düzeltin.',size=9,color=MUTED).pack(anchor='w')
        actions=tk.Frame(right,bg=WHITE)
        actions.grid(row=4,column=0,sticky='ew',padx=16,pady=14)
        self.cover_btn=ttk.Button(actions,text='Kapak olarak onayla',style='Primary.TButton',command=self.approve_cover)
        self.cover_btn.pack(fill='x',pady=(0,6))
        self.cover_continued_btn=ttk.Button(actions,text='Kapağın devamı olarak işaretle',
                                            command=self.approve_cover_continued)
        self.cover_continued_btn.pack(fill='x',pady=(0,6))
        self.attach_btn=ttk.Button(actions,text='Devam sayfası olarak işaretle',command=self.approve_attachment)
        self.attach_btn.pack(fill='x',pady=(0,6))
        self.separator_btn=ttk.Button(actions,text='Ayraç sayfası olarak işaretle',command=self.approve_separator)
        self.separator_btn.pack(fill='x',pady=(0,6))
        self.cancel_btn=ttk.Button(actions,text='İptal sayfası olarak işaretle',command=self.approve_cancelled)
        self.cancel_btn.pack(fill='x',pady=(0,6))
        self.reset_btn=ttk.Button(actions,text='Otomatik karara dön',command=self.reset_decision)
        self.reset_btn.pack(fill='x')
        tk.Frame(right,bg=LINE,height=1).grid(row=5,column=0,sticky='ew',padx=16,pady=(0,10))
        self.label(right,'OLUŞACAK BELGELER',size=9,bold=True,color=MUTED).grid(row=6,column=0,sticky='w',padx=16)
        self.group_tree=ttk.Treeview(right,columns=('number','count'),show='headings',height=4,selectmode='none')
        self.group_tree.heading('number',text='PDF adı')
        self.group_tree.heading('count',text='Sayfa')
        self.group_tree.column('number',width=175,minwidth=80)
        self.group_tree.column('count',width=45,minwidth=35,stretch=False,anchor='center')
        self.group_tree.grid(row=7,column=0,sticky='ew',padx=12,pady=(8,0))
        self.group_tree.bind('<Double-1>',self.show_group_pages)
        self.group_hint=self.label(right,'Belge satırına çift tıklayarak sayfaları görün.',
                                  size=9,color=MUTED,wraplength=254,anchor='w',justify='left')
        self.group_hint.grid(row=8,column=0,sticky='ew',padx=16,pady=8)
        export=tk.Frame(right_outer,bg=WHITE)
        export.grid(row=1,column=0,columnspan=2,sticky='ew',padx=16,pady=(10,16))
        self.output_label=self.label(export,'',size=9,color=MUTED,wraplength=254,anchor='w',justify='left')
        self.output_label.pack(fill='x',pady=(0,8))
        self.export_note=self.label(export,'',size=9,color=MUTED,wraplength=254,anchor='w',justify='left')
        self.export_note.pack(fill='x',pady=(0,8))
        self.export_btn=ttk.Button(export,text='Onayla ve kaydet',style='Primary.TButton',command=self.export)
        self.export_btn.pack(fill='x')

        footer=tk.Frame(self.root,bg=WHITE,highlightbackground=LINE,highlightthickness=1)
        footer.grid(row=3,column=0,sticky='ew')
        footer.grid_columnconfigure(0,weight=1)
        tk.Label(footer,textvariable=self.status_var,font=('Segoe UI',9),fg=MUTED,bg=WHITE,
                 anchor='w',wraplength=950,justify='left').grid(row=0,column=0,sticky='ew',padx=24,pady=12)
        self.progress=ttk.Progressbar(footer,mode='determinate',length=190)
        self.progress.grid(row=0,column=1,padx=24,pady=12)
        self.version_label=self.label(footer,f'Arar v{__version__}  •  ZORKAS A.Ş.',size=9,color=MUTED)
        self.version_label.grid(row=0,column=2,padx=(0,24),pady=12)

    def open_help(self):
        """Hand the address to the default browser; Arar itself opens no connection."""
        try:
            opened=webbrowser.open(HELP_URL)
        except (OSError,webbrowser.Error):
            opened=False
        if not opened:
            messagebox.showinfo('Yardım','Tarayıcı açılamadı. Yardım için şu adresi ziyaret edin:\n\n'+HELP_URL,
                                parent=self.root)

    def _category(self):
        """Category of the open workspace: the scan's own one, or the manual choice."""
        if self.scan_job_id:
            job=self.scan_store.get(self.scan_job_id)
            return job['category'] if job else ''
        return self.manual_category

    def _show_category(self):
        category=self._category()
        self.category_box.configure(values=self.settings.categories)
        self.category_var.set(category or 'Kategori seçin…')
        self.category_label.configure(text='Açık taramanın kategorisi' if self.scan_job_id else 'Elle eklenen PDF’lerin kategorisi',
                                      fg=TEXT if category else AMBER)
        self.scan_category_box.configure(values=self.settings.categories)
        self.incoming_box.configure(values=['Seçim yok',*self.settings.categories])
        incoming=self.scan_worker.category
        self.incoming_var.set(incoming or 'Kategori seçin…')
        needed=self.settings.auto_watch and any(folder not in self.settings.input_categories
                                                for folder in self.settings.input_dirs)
        self.incoming_label.configure(fg=AMBER if needed and not incoming else TEXT)

    def _category_selected(self,event=None):
        self.category_box.selection_clear()
        index=self.category_box.current()
        if self.busy or index<0:
            return
        if self.scan_job_id:
            self.scan_store.set_category([self.scan_job_id],self.settings.categories[index])
            self._refresh_scan_queue()
        else:
            self.manual_category=self.settings.categories[index]
        self._show_category()
        self._refresh_summary()

    def _incoming_selected(self,event=None):
        """Scans queued from now on get this category; those already listed keep theirs."""
        self.incoming_box.selection_clear()
        index=self.incoming_box.current()
        if index<0:
            return
        self.scan_worker.category=['',*self.settings.categories][index]
        self._show_category()
        self.status_var.set(f'Bundan sonra gelen taramaların kategorisi: {self.scan_worker.category}.'
                            if self.scan_worker.category else
                            'Gelen taramalar için kategori seçimi kaldırıldı; kategorileri listeden verilir.')

    def _scan_category_selected(self,event=None):
        index=self.scan_category_box.current()
        self.scan_category_box.set('Kategori ver…')
        self.scan_category_box.selection_clear()
        if self.busy or index<0:
            return
        selected=self._selected_scan_ids()
        if not selected:
            messagebox.showinfo('Tarama seçilmedi','Kategori vermek için tabloda bir veya daha fazla tarama seçin.',
                                parent=self.root)
            return
        category=self.settings.categories[index]
        changed=self.scan_store.set_category(selected,category)
        self._show_category()
        self._refresh_scan_queue()
        self._refresh_summary()
        self.status_var.set(f'{len(changed)} taramanın kategorisi {category} yapıldı.'+
                            (' Kaydedilmekte olan taramalar değişmedi.' if len(changed)<len(selected) else ''))

    def _category_missing(self):
        """Ask for the category before a manual analysis; True while there is none."""
        if self.scan_job_id or self.manual_category:
            return False
        self.status_var.set('Taramayı başlatmadan önce kategori seçin.')
        messagebox.showwarning('Kategori seçilmedi','Taramayı başlatmadan önce üst bölümdeki listeden bir kategori '
                               'seçin. Belgeler bu kategoriyle kaydedilir.',parent=self.root)
        self.category_box.focus_set()
        return True

    def _scroll_inspector(self,event):
        widget=self.root.winfo_containing(event.x_root,event.y_root)
        if widget is not None and str(widget).startswith(str(self.inspector_panel)):
            self.inspector_canvas.yview_scroll(-int(event.delta/120),'units')

    def _set_busy(self,value):
        self.busy=value
        if not value:
            self.operation=None
        state='disabled' if value else 'normal'
        for button in (self.add_btn,self.example_btn,self.remove_btn,self.clear_btn,self.settings_btn):
            button.configure(state=state)
        if self.scan_job_id:
            for button in (self.add_btn,self.example_btn):
                button.configure(state='disabled')
        self.category_box.configure(state='disabled' if value else 'readonly')
        self.scan_category_box.configure(state='disabled' if value else 'readonly')
        self.scan_open_btn.configure(state=state)
        self.scan_approve_btn.configure(state=state)
        self.scan_remove_btn.configure(state=state)
        self.scan_clear_btn.configure(state=state)
        self.analyze_btn.configure(state='normal' if self.pages and not value else 'disabled')
        self.stop_btn.configure(state='normal' if value else 'disabled')
        self.continue_btn.configure(state='normal' if not value and self._resume_index() is not None else 'disabled')
        self._refresh_summary()
        self._inspector()

    def add_files(self):
        if self.busy:
            return
        paths=filedialog.askopenfilenames(title='PDF dosyalarını seçin',filetypes=[('PDF belgeleri','*.pdf')])
        if paths:
            self._import(paths)

    def add_examples(self):
        if self.busy:
            return
        if not self.settings.examples_dir:
            messagebox.showinfo('Örnek klasörü seçilmedi',
                'Ayarlar → Örnek dosyalar bölümünden örnek PDF klasörünü seçin.',parent=self.root)
            return
        try:
            folder=local_path(self.settings.examples_dir,must_exist=True)
            if not folder.is_dir():
                raise ValueError('Seçilen konum bir klasör değil.')
            paths=sorted(path for path in folder.rglob('*') if path.is_file() and path.suffix.lower()=='.pdf')
        except (OSError,ValueError) as exc:
            messagebox.showerror('Örnek klasörü açılamadı',
                'Klasörü kontrol edin veya Ayarlar → Örnek dosyalar bölümünden yeniden seçin.\n\n'+str(exc),parent=self.root)
            return
        if not paths:
            messagebox.showwarning('Örnek PDF bulunamadı',
                'Klasörde PDF dosyası yok. Seçtiğiniz klasörü kontrol edin.',parent=self.root)
            return
        self._import(paths)

    def _import(self,paths):
        if self.scan_job_id:
            return
        self.cancel.clear()
        self.operation='import'
        self._set_busy(True)
        self.status_var.set('PDF sayfaları içe aktarılıyor…')
        def work():
            imported=[]
            errors=[]
            for value in paths:
                if self.cancel.is_set():
                    break
                try:
                    path=str(local_path(value,must_exist=True))
                    if path in self.sources:
                        continue
                    imported.extend(list_pages(path))
                except Exception as exc:
                    errors.append(Path(value).name+': '+str(exc))
            self.events.put(('imported',imported,errors))
        threading.Thread(target=work,daemon=True).start()

    def remove_source(self):
        indices=self.source_list.curselection()
        if self.busy or not indices:
            return
        if self.scan_job_id:
            self.clear_files()
            return
        removed={self.sources[i] for i in indices}
        self.pages=[p for p in self.pages if p.source not in removed]
        self.sources=[source for source in self.sources if source not in removed]
        self.selected=None
        self.preview_cache.clear()
        self.preview_data=None
        self.preview_zoom=1.0
        self.preview_layout=None
        self.preview_generation+=1
        self.preview_min_generation=self.preview_generation
        self._refresh()
        self._draw_preview()
        self.status_var.set(f'{len(removed)} kaynak dosya çalışma alanından kaldırıldı.')

    def _remove_pages(self,pages):
        removed={id(page) for page in pages}
        self.pages=[p for p in self.pages if id(p) not in removed]
        self.sources=[source for source in self.sources if any(p.source==source for p in self.pages)]
        self.selected=None
        self.preview_cache.clear()
        self.preview_data=None
        self.preview_zoom=1.0
        self.preview_layout=None
        self.preview_generation+=1
        self.preview_min_generation=self.preview_generation
        self.progress.configure(maximum=max(len(self.pages),1),
                                value=sum(p.state!='pending' for p in self.pages))
        self._refresh()
        self._draw_preview()

    def clear_files(self):
        if self.busy:
            return
        self._save_scan_review()
        self.scan_job_id=None
        self.scan_auto_open=False
        self.pages.clear()
        self.sources.clear()
        self.selected=None
        self.preview_generation+=1
        self.preview_cache.clear()
        self.preview_data=None
        self.preview_layout=None
        self.preview_zoom=1.0
        self.photo=None
        self._show_category()
        self.preview_title.configure(text='Sayfa önizlemesi')
        self.progress.configure(value=0)
        self._refresh()
        self._draw_preview()
        self.status_var.set('Dosyalar çalışma alanından temizlendi. Yeni PDF ekleyebilirsiniz.')

    def _save_scan_review(self):
        if self.scan_job_id:
            job=self.scan_store.get(self.scan_job_id)
            if job and job['status'] in ('review','error'):
                self.scan_store.update(self.scan_job_id,pages=encode_pages(self.pages),status='review')
                self.scan_problems.pop(self.scan_job_id,None)

    def _scan_tick(self):
        self.scan_after=None
        if self.closing:
            return
        try:
            self.scan_worker.settings=replace(self.settings)
            if self.settings.auto_watch:
                self.scan_worker.start()
            self._refresh_scan_queue()
            # grab_current() looks the window up by name and fails for Tk's own
            # combobox popdown, so ask Tk directly whether any grab is active.
            if self.scan_auto_open and not self.pages and not self.busy and not self.root.tk.call('grab','current'):
                self.open_scan(automatic=True)
            if self.tick_failed:
                self.tick_failed=False
                self.watch_error=''
                self._refresh_scan_queue()
        except Exception as exc:
            self.tick_failed=True
            self.watch_error=str(exc) or type(exc).__name__
            self.watch_var.set('İzleme hatası: '+self.watch_error)
        self.scan_after=self.root.after(1000,self._scan_tick)

    def _refresh_scan_queue(self):
        jobs=self.scan_store.jobs(pending_only=True,include_pages=False)
        labels={'queued':'Sırada','analyzing':'Analiz ediliyor','review':'Onay bekliyor',
                'error':'Kontrol gerekli','exporting':'Kaydediliyor'}
        tree=self.scan_tree
        self.scan_ids=[job['id'] for job in jobs]
        self.scan_problems={job_id:value for job_id,value in self.scan_problems.items() if job_id in self.scan_ids}
        for position,job in enumerate(jobs):
            problem=self._scan_problem(job)
            values=(job['label'],Path(job['original']).name,job['category'] or 'Seçilmedi',labels[job['status']],
                    self._scan_progress_text(job),self._scan_save_text(job,problem),self._scan_added_text(job['created']))
            if tree.exists(job['id']):
                tree.item(job['id'],values=values,tags=(job['status'],))
                if tree.index(job['id'])!=position:
                    tree.move(job['id'],'',position)
            else:
                tree.insert('',position,iid=job['id'],values=values,tags=(job['status'],))
        for item in tree.get_children():
            if item not in self.scan_ids:
                tree.delete(item)
        if self.scan_ids:
            self.scan_empty.place_forget()
            if not self._selected_scan_ids():
                tree.selection_set(self.scan_ids[0])
        else:
            self.scan_empty.place(in_=tree,relx=.5,rely=.5,anchor='center')
        counts={status:sum(job['status']==status for job in jobs) for status in labels}
        parts=[f"{counts[status]} {text}" for status,text in (('analyzing','analiz ediliyor'),('queued','sırada'),
               ('review','onay bekliyor'),('error','kontrol gerekli'),('exporting','kaydediliyor')) if counts[status]]
        self.scan_summary.configure(text=(f'{len(jobs)} işlem • '+' • '.join(parts)) if jobs else 'bekleyen tarama yok')
        self._update_scan_note()
        state='İzleme açık' if self.settings.auto_watch else 'İzleme kapalı'
        self.watch_var.set(state+f' • {len(jobs)} bekleyen işlem'+(' • '+self.watch_error if self.watch_error else ''))

    def _toggle_scans(self,event=None):
        self.scans_open=not self.scans_open
        if self.scans_open:
            self.scan_body.grid()
        else:
            self.scan_body.grid_remove()
        self.scan_arrow.configure(text='▾' if self.scans_open else '▸')

    def _scan_problem(self,job):
        """Why this scan cannot be saved as is ('' when it can); page problems of review scans are cached."""
        if job['status']!='review':
            return approval_problem(job['status'],[],job['error'],grouping=self.settings.grouping)
        return self._scan_page_problem(job) or ('' if job['category'] else CATEGORY_MISSING)

    def _scan_page_problem(self,job):
        if job['id']==self.scan_job_id:  # Open scan: decisions are live in the workspace.
            return approval_problem('review',self.pages,grouping=self.settings.grouping,reviewing=True)
        if job['id'] not in self.scan_problems:
            stored=self.scan_store.get(job['id'])
            self.scan_problems[job['id']]=approval_problem('review',decode_pages(stored['pages']),
                                                           grouping=self.settings.grouping) if stored else ''
        return self.scan_problems[job['id']]

    @staticmethod
    def _scan_save_text(job,problem):
        if not problem:
            return '✓ Kaydedilebilir'
        if problem==CATEGORY_MISSING:
            return '⚠ Kategori seçin'
        return {'review':'⚠ Önce inceleyin','error':'⚠ Önce inceleyin','exporting':'… Kaydediliyor'}.get(
            job['status'],'… Analiz bitince')

    def _update_scan_note(self):
        selected=self._selected_scan_ids()
        jobs={job['id']:job for job in self.scan_store.jobs(pending_only=True,include_pages=False)}
        if not selected or any(job_id not in jobs for job_id in selected):
            self.scan_note.set('Bir tarama seçin: kaydedilip kaydedilemeyeceğinin nedeni burada yazar. '
                               'Doğrudan kaydedilebilenler için “Seçilenleri onayla ve kaydet”i kullanın.')
            self.scan_note_label.configure(fg=MUTED)
            return
        problems=[(Path(jobs[job_id]['original']).name,self._scan_problem(jobs[job_id])) for job_id in selected]
        blocked=[item for item in problems if item[1]]
        if len(selected)==1:
            name,problem=problems[0]
            if jobs[selected[0]]['category']:
                name+=' • '+jobs[selected[0]]['category']
            self.scan_note.set(f'{name}: '+(problem if problem else
                'Kaydedilebilir. “Seçilenleri onayla ve kaydet” ile arşive yazabilir veya önce inceleyebilirsiniz.'))
        else:
            lines=[f'{len(selected)} tarama seçili: {len(selected)-len(blocked)} kaydedilebilir'
                   +(f', {len(blocked)} atlanacak.' if blocked else '.')]
            lines.extend(f'• {name}: {problem}' for name,problem in blocked[:3])
            if len(blocked)>3:
                lines.append(f'• … ve {len(blocked)-3} tarama daha')
            self.scan_note.set('\n'.join(lines))
        self.scan_note_label.configure(fg=AMBER if blocked else GREEN)

    def _selected_scan_ids(self):
        return [item for item in self.scan_tree.selection() if item in self.scan_ids]

    def _selected_scan_id(self):
        """The selected scan, or None unless exactly one is selected."""
        selected=self._selected_scan_ids()
        return selected[0] if len(selected)==1 else None

    def _scan_progress_text(self,job):
        done,total=self.scan_progress.get(job['id'],(0,0))
        if job['status']=='analyzing' and total:
            filled=round(10*done/total)
            return '█'*filled+'░'*(10-filled)+f'  {done}/{total} (%{round(100*done/total)})'
        if job['status']=='analyzing':
            return '░'*10+'  başlıyor'
        if job['status']=='review':
            return '█'*10+'  analiz tamam'
        if job['status']=='error':
            return 'Analiz hatası; kontrol edin'
        if job['status']=='exporting':
            return 'Arşive yazılıyor'
        return 'Sıra bekliyor'

    @staticmethod
    def _scan_added_text(created):
        try:
            moment=datetime.fromisoformat(created)
        except ValueError:
            return ''
        return moment.strftime('%H:%M' if moment.date()==datetime.now(moment.tzinfo).date() else '%d.%m %H:%M')

    def open_scan(self,automatic=False):
        if self.busy:
            return
        jobs=[job for job in self.scan_store.jobs(pending_only=True,include_pages=False) if job['status'] in ('review','error')]
        if automatic:
            job=next(iter(jobs),None)
        else:
            if len(self._selected_scan_ids())>1:
                messagebox.showinfo('Tek tarama seçin','Birden fazla tarama seçili. İncelemek için tek bir tarama '
                                    'seçin; çoklu seçim “Seçilenleri onayla ve kaydet” içindir.',parent=self.root)
                return
            job_id=self._selected_scan_id()
            job=next((job for job in jobs if job['id']==job_id),None)
        if not job:
            if not automatic:
                self._explain_scan_not_ready()
            return
        job=self.scan_store.get(job['id'])
        if self.pages and not self.scan_job_id:
            if not automatic:
                text='Taramayı açmak için önce mevcut çalışma alanını kaydedin veya temizleyin.'
                self.status_var.set(text)
                messagebox.showinfo('Tarama açılamadı',text,parent=self.root)
            return
        self._save_scan_review()
        self.scan_job_id=job['id']
        self.scan_auto_open=False
        self.pages=decode_pages(job['pages'])
        self.sources=list(dict.fromkeys(page.source for page in self.pages))
        self.selected=None
        self.inspected_key=None
        self.preview_generation+=1
        self.preview_min_generation=self.preview_generation
        self.preview_cache.clear()
        self.preview_data=None
        self.preview_zoom=1.0
        self.preview_layout=None
        self.page_sort_column=None
        self._show_category()
        self._refresh()
        self.page_tree.yview_moveto(0)
        self._page_selected()
        self.status_var.set(job['label']+' • '+Path(job['original']).name+' • '+
                            (job['error'] or 'İnceleyip Onayla ve kaydet düğmesine basın.'))
        if self.pages and self.pages[0].first_page_error:
            messagebox.showerror('İlk sayfa kontrolü',self.pages[0].reason,parent=self.root)
        elif any(page.duplicate_cover and page.state=='review' and not page.decision for page in self.pages):
            self._prompt_duplicates()

    def _explain_scan_not_ready(self):
        job_id=self._selected_scan_id()
        job=next((job for job in self.scan_store.jobs(pending_only=True,include_pages=False)
                  if job['id']==job_id),None)
        if job is None:
            text='İncelenecek tarama yok. Listeden bir tarama seçin.'
        elif job['status']=='analyzing':
            done,total=self.scan_progress.get(job['id'],(0,0))
            text=('Bu tarama şu an analiz ediliyor'+(f' ({done}/{total} sayfa)' if total else '')+
                  '. Analiz bitince listede “Onay bekliyor” görünür ve Taramayı incele ile açılabilir.')
        elif job['status']=='queued':
            text='Bu tarama analiz sırasında bekliyor. Sıra gelip analiz bitince Taramayı incele ile açılabilir.'
        else:
            text='Bu tarama şu an kaydediliyor; tamamlanınca listeden kalkar.'
        self.status_var.set(text)
        messagebox.showinfo('Tarama henüz hazır değil',text,parent=self.root)

    def approve_selected_scans(self):
        if self.busy:
            return
        ids=self._selected_scan_ids()
        if not ids:
            messagebox.showinfo('Tarama seçilmedi','Onaylamak için tabloda bir veya daha fazla tarama seçin. '
                                'Ctrl veya Shift ile çoklu seçim yapabilir, Ctrl + A ile tümünü seçebilirsiniz.',
                                parent=self.root)
            return
        try:
            self.settings.validate_scan_paths()
            archive_root=local_path(self.settings.archive_dir)
        except (ValueError,OSError) as exc:
            messagebox.showerror('Klasör kullanılamıyor',str(exc),parent=self.root)
            return
        self._save_scan_review()
        ready=[]
        skipped=[]
        for job_id in ids:
            job=self.scan_store.get(job_id)
            if not job:
                continue
            name=Path(job['original']).name
            pages=decode_pages(job['pages']) if job['status']=='review' else []
            problem=approval_problem(job['status'],pages,job['error'],grouping=self.settings.grouping,
                                     category=job['category'])
            if problem:
                skipped.append(f'{name}: {problem}')
            else:
                ready.append((job,build_groups(pages,self.settings.grouping)[0]))
        listing=lambda lines:'\n'.join('• '+line for line in lines[:12])+('\n• …' if len(lines)>12 else '')
        if not ready:
            messagebox.showinfo('Onaylanacak tarama yok','Seçilen taramalar doğrudan onaylanamıyor:\n\n'+listing(skipped),
                                parent=self.root)
            return
        text=(f'{len(ready)} tarama, toplam {sum(len(groups) for _,groups in ready)} PDF olarak '
              'tek tek açılmadan onaylanıp arşive kaydedilecek.')
        if skipped:
            text+=f'\n\nAtlanacak ({len(skipped)}):\n'+listing(skipped)
        if not messagebox.askyesno('Seçili taramaları onayla',text+'\n\nDevam edilsin mi?',parent=self.root):
            return
        self._set_busy(True)
        self.stop_btn.configure(state='disabled')
        self.operation='export'
        self.status_var.set(f'{len(ready)} tarama arşive kaydediliyor…')
        def work():
            saved=[]
            failed=[]
            for job,groups in ready:
                try:
                    paths=archive_approved(self.scan_store,job,groups,archive_root)
                    saved.append((job['id'],Path(job['original']).name,len(paths)))
                except Exception as exc:
                    failed.append(f"{Path(job['original']).name}: {exc}")
            self.events.put(('batch_archived',saved,failed,skipped))
        threading.Thread(target=work,daemon=True).start()

    def remove_scan(self,clear_all=False):
        if self.busy:
            return
        if clear_all:
            job_ids=[job['id'] for job in self.scan_store.jobs(pending_only=True,include_pages=False)]
        else:
            job_ids=self._selected_scan_ids()
        removed=self.scan_store.dismiss(job_ids)
        if self.scan_job_id in removed:
            self.clear_files()
        self.scan_auto_open=False
        self._refresh_scan_queue()
        self.status_var.set(f'{len(removed)} tarama listeden kaldırıldı. Kaynak PDF’ler ve arşiv dosyaları korundu.'
                            if removed else 'Kaldırılacak tarama yok. Kayıt sürerken işlem listeden kaldırılamaz.')

    def _review_interaction(self,event=None):
        if self.operation=='analysis':
            self.review_during_analysis=True

    def _source_selected(self,event=None):
        selection=self.source_list.curselection()
        if selection:
            active=self.source_list.index('active')
            source=self.sources[active if active in selection else selection[-1]]
            index=next((i for i,p in enumerate(self.pages) if p.source==source and self._listed(p)),None)
            if index is not None:
                self.page_tree.selection_set(str(index))
                self.page_tree.see(str(index))

    def _page_selected(self,event=None):
        items=self.page_tree.selection()
        if not items:
            return
        index=int(items[0])
        if index>=len(self.pages):
            return
        if self.selected is not None and self.selected!=index:
            self._review_interaction()
        if self.selected!=index:
            self.preview_zoom=1.0
            self.preview_layout=None
        self.selected=index
        page=self.pages[index]
        self._inspector()
        self.preview_title.configure(text=Path(page.source).name+'  •  Sayfa '+str(page.index+1)+'  •  ID '+str(index+1))
        self.preview_generation+=1
        generation=self.preview_generation
        key=(page.source,page.index)
        if key in self.preview_cache:
            self.preview_data=self.preview_cache[key]
            self.preview_cache.move_to_end(key)
            self._draw_preview()
            return
        self.preview_data=None
        self._draw_preview('Önizleme hazırlanıyor…')
        def work():
            try:
                data=render_page(*key,max_size=(2400,3200))
                self.events.put(('preview',generation,key,data))
            except Exception as exc:
                self.events.put(('preview_error',generation,str(exc)))
        threading.Thread(target=work,daemon=True).start()

    def _resize_preview(self,event=None):
        if self.debounce:
            self.root.after_cancel(self.debounce)
        self.debounce=self.root.after(80,self._draw_preview)

    def change_zoom(self,value,anchor=None):
        if not self.preview_data:
            return
        self.preview_zoom=max(.25,min(4.0,value))
        self._draw_preview(anchor=anchor)

    def fit_preview(self):
        self.preview_layout=None
        self.change_zoom(1.0)

    def _preview_wheel(self,event):
        if event.state & 0x4:
            self.change_zoom(self.preview_zoom*(1.25 if event.delta>0 else .8),(event.x,event.y))
        elif event.state & 0x1:
            self.canvas.xview_scroll(-int(event.delta/120),'units')
        else:
            self.canvas.yview_scroll(-int(event.delta/120),'units')
        return 'break'

    def _draw_preview(self,message='PDF ekleyin ve bir sayfa seçin.',anchor=None):
        if self.debounce:
            self.root.after_cancel(self.debounce)
        self.debounce=None
        width,height=self.canvas.winfo_width(),self.canvas.winfo_height()
        self.zoom_var.set(f'{round(self.preview_zoom*100)}%')
        enabled=bool(self.preview_data)
        self.zoom_fit_btn.configure(state='normal' if enabled else 'disabled')
        self.zoom_out_btn.configure(state='normal' if enabled and self.preview_zoom>.25 else 'disabled')
        self.zoom_in_btn.configure(state='normal' if enabled and self.preview_zoom<4 else 'disabled')
        if width<10 or height<10:
            return
        anchor=anchor or (width/2,height/2)
        point=(.5,.5)
        if self.preview_layout:
            old_x,old_y,old_w,old_h=self.preview_layout
            point=((self.canvas.canvasx(anchor[0])-old_x)/old_w,
                   (self.canvas.canvasy(anchor[1])-old_y)/old_h)
        self.canvas.delete('all')
        if not self.preview_data:
            self.preview_layout=None
            self.canvas.configure(scrollregion=(0,0,width,height),cursor='')
            self.canvas.xview_moveto(0)
            self.canvas.yview_moveto(0)
            self.canvas.create_text(width/2,height/2,text=message,fill=MUTED,
                                    font=('Segoe UI',12),width=max(80,width-50))
            return
        image,page_size=self.preview_data
        factor=min((width-36)/image.width,(height-28)/image.height)*self.preview_zoom
        w,h=max(1,int(image.width*factor)),max(1,int(image.height*factor))
        displayed=image.resize((w,h),Image.Resampling.LANCZOS)
        self.photo=ImageTk.PhotoImage(displayed)
        area_w,area_h=max(width,w+36),max(height,h+28)
        x,y=(area_w-w)/2,(area_h-h)/2
        self.preview_layout=(x,y,w,h)
        self.canvas.configure(scrollregion=(0,0,area_w,area_h),cursor='fleur' if area_w>width or area_h>height else '')
        self.canvas.create_rectangle(x+3,y+3,x+w+3,y+h+3,fill='#bdc8d7',outline='')
        self.canvas.create_image(x,y,image=self.photo,anchor='nw')
        if self.selected is not None and self.selected<len(self.pages):
            colors={'barcode':TEAL,'blue':'#276ac4','black':AMBER,'faint':AMBER}
            for item in self.pages[self.selected].evidence:
                a,b,c,d=item.box
                left,top=x+a*w/page_size[0],y+b*h/page_size[1]
                right,bottom=x+c*w/page_size[0],y+d*h/page_size[1]
                color=colors.get(item.kind,AMBER)
                self.canvas.create_rectangle(left,top,right,bottom,outline=color,width=2)
                if item.kind in ('blue','black','faint'):
                    # The highest accuracy setting that still keeps this stamp,
                    # above the box, or below it at the top edge of the page.
                    above=top-3>y+12
                    self.canvas.create_text((left+right)/2,top-3 if above else bottom+3,
                                            text='%'+str(round(item.confidence*100)),fill=color,
                                            anchor='s' if above else 'n',font=('Segoe UI',9,'bold'))
        self.canvas.xview_moveto(max(0,min((area_w-width)/area_w,(x+point[0]*w-anchor[0])/area_w)))
        self.canvas.yview_moveto(max(0,min((area_h-height)/area_h,(y+point[1]*h-anchor[1])/area_h)))

    def _can_review_selected(self):
        return (self.selected is not None and self.selected<len(self.pages) and
                self.pages[self.selected].state!='pending' and
                (not self.busy or self.operation=='analysis'))

    def _inspector(self,reset_barcode=False):
        page=self.pages[self.selected] if self.selected is not None and self.selected<len(self.pages) else None
        can_review=self._can_review_selected()
        for button in (self.cover_btn,self.cover_continued_btn,self.attach_btn,self.separator_btn,self.cancel_btn,
                       self.reset_btn):
            button.configure(state='normal' if can_review else 'disabled')
        self.barcode_entry.configure(state='normal' if can_review else 'disabled')
        if not page:
            self.state_label.configure(text='Sayfa seçin',fg=TEXT)
            self.reason_label.configure(text='Analiz sonucu ve kullanıcı kararları burada görünür.')
            self.stamp_label.configure(text='—')
            self.barcode_var.set('')
            self.inspected_key=None
            self.inspected_number=''
            return
        state=page.effective_state
        label=STATE_LABELS[state]+(' • Onaylandı' if page.decision else '')
        self.state_label.configure(text=label,fg=TEAL if state in COVER_STATES else AMBER if state=='review'
                                   else MUTED if state in SKIPPED_STATES else TEXT)
        self.reason_label.configure(text=('Kullanıcı kararı uygulandı.\n' if page.decision else '')+page.reason)
        self.stamp_label.configure(text=STAMP_LABELS[page.stamp])
        key=(page.source,page.index)
        has_draft=self.inspected_key==key and self.barcode_var.get()!=self.inspected_number
        if reset_barcode or not has_draft:
            self.barcode_var.set(page.number)
        self.inspected_key=key
        self.inspected_number=page.number

    def _refresh(self):
        self.source_list.delete(0,'end')
        for source in self.sources:
            count=sum(p.source==source for p in self.pages)
            self.source_list.insert('end',f'{Path(source).name}  ({count} sayfa)')
        self.page_tree.delete(*self.page_tree.get_children())
        for i,page in enumerate(self.pages):
            self._update_row(i,page,sort=False,append=True)
        self._sort_page_rows()
        self._set_busy(self.busy)
        self._refresh_summary()
        rows=self.page_tree.get_children()
        if rows and (self.selected is None or not self.page_tree.exists(str(self.selected))):
            self.selected=None
            self.page_tree.selection_set(rows[0])

    def _listed(self,page):
        """Whether the page has a row: separator sheets only when the setting shows them."""
        return self.settings.show_separators or page.effective_state!='separator'

    def sort_pages(self,column):
        if column not in ('id','page','state','number'):
            return
        self._review_interaction()
        self.page_sort_reverse=not self.page_sort_reverse if self.page_sort_column==column else False
        self.page_sort_column=column
        self._sort_page_rows()
        self.page_tree.yview_moveto(0)

    def _sort_page_rows(self):
        column=self.page_sort_column
        for key,title in (('id','ID'),('page','Sayfa'),('state','Durum'),('number','Barkod')):
            arrow=(' ▼' if self.page_sort_reverse else ' ▲') if column==key else ''
            self.page_tree.heading(key,text=title+arrow)
        if column is None:
            return
        def key(index):
            page=self.pages[index]
            if column=='id':
                return index
            if column=='page':
                return (page.source,page.index)
            if column=='state':
                return STATE_LABELS[page.effective_state].casefold()
            return tuple((1,int(part)) if part.isdigit() else (0,part.casefold())
                         for part in re.split(r'(\d+)',page.number))
        listed=[i for i in range(len(self.pages)) if self.page_tree.exists(str(i))]
        ordered=sorted(listed,key=key,reverse=self.page_sort_reverse)
        for position,index in enumerate(ordered):
            self.page_tree.move(str(index),'',position)

    def _update_row(self,i,page,*,sort=True,append=False):
        """Show page i in the list, or take its row away while it is a hidden separator.

        append: rows are being added in page order, so a new row goes last.
        """
        if not self._listed(page):
            if self.page_tree.exists(str(i)):
                self.page_tree.delete(str(i))
                if self.selected==i:
                    self._select_after(i)
            return
        state=page.effective_state
        mark='✓ ' if state in ('cover','cover_continued','attachment') else '! ' if state=='review' else ''
        values=(str(i+1),mark+str(page.index+1),STATE_LABELS[state]+(' *' if page.decision else ''),page.number or '—')
        old_values=self.page_tree.item(str(i),'values') if self.page_tree.exists(str(i)) else ()
        if self.page_tree.exists(str(i)):
            self.page_tree.item(str(i),values=values,tags=(page.effective_state,))
        else:
            rows=() if append else self.page_tree.get_children()
            position=next((n for n,row in enumerate(rows) if int(row)>i),'end')
            self.page_tree.insert('',position,iid=str(i),values=values,tags=(page.effective_state,))
            if self.page_sort_column is not None:
                old_values=None
        if sort and (old_values is None or self.page_sort_column in ('state','number') and old_values!=values):
            self._sort_page_rows()

    def _select_after(self,index):
        """Move the selection on from a page whose row was hidden."""
        # Not a user choice: clearing self.selected keeps this from counting
        # as the user's own review interaction.
        self.selected=None
        rows=self.page_tree.get_children()
        following=next((row for row in rows if int(row)>index),rows[-1] if rows else None)
        if following is not None:
            self.page_tree.selection_set(following)
            self.page_tree.see(following)
        else:
            self.preview_data=None
            self._inspector()
            self._draw_preview()

    def _refresh_summary(self):
        groups,unassigned=build_groups(self.pages,self.settings.grouping)
        review=sum(p.effective_state=='review' or (p.effective_state=='cover' and not p.number) for p in self.pages)
        counts=(len(self.pages),sum(p.effective_state=='cover' for p in self.pages),review,len(groups))
        for label,number in zip(self.stats,counts):
            label.configure(text=str(number))
        self.group_tree.delete(*self.group_tree.get_children())
        category=self._category()
        for i,group in enumerate(groups):
            self.group_tree.insert('','end',iid=str(i),values=(group.number+('_'+category if category else '')+'.pdf',len(group.pages)))
        pending=sum(p.effective_state=='pending' for p in self.pages)
        waiting=sum(p.effective_state=='attachment' for p in unassigned)
        separators=sum(p.effective_state=='separator' for p in self.pages)
        cancelled=sum(p.effective_state=='cancelled' for p in self.pages)
        hints=[]
        if review:
            hints.append(f'{review} sayfa inceleme bekliyor.')
        if pending:
            hints.append(f'{pending} sayfa analiz bekliyor.')
        if waiting:
            hints.append(f'{waiting} devam sayfası henüz belgeye atanmadı.')
        if separators:
            hints.append(f'{separators} ayraç sayfası atlandı; kaydedilmez.')
        if cancelled:
            hints.append(f'{cancelled} iptal sayfası kaldırıldı; kaydedilmez.')
        self.group_hint.configure(text=' '.join(hints) if review or pending or waiting else
                                  ' '.join(hints+['Belge satırına çift tıklayarak sayfaları görün.']))
        self.output_label.configure(text='Ana arşiv: '+self.settings.archive_dir)
        problem=self._export_problem()
        self.export_btn.configure(state='disabled' if problem else 'normal')
        ready=self._export_pages()
        if len(ready)<len(self.pages):
            count=len(build_groups(ready,self.settings.grouping)[0])
            note=(f'✓ Hazır: tamamlanan {count} belge kaydedilebilir. Kaydedilen sayfalar listeden çıkar; '
                  'kalanlar için taramaya devam edin.')
        else:
            note=f'✓ Hazır: {len(groups)} PDF oluşacak. Onayla ve kaydet ile arşive yazabilirsiniz.'
        self.export_note.configure(text=problem or note,fg=AMBER if problem else GREEN)

    def _resume_index(self):
        """First page analysis can continue from after a stop (None when there is none)."""
        first=next((i for i,p in enumerate(self.pages) if p.state=='pending'),None)
        if first is None or all(p.state=='pending' for p in self.pages):
            return None
        return first

    def _export_pages(self):
        """Pages the workspace can save now.

        Normally every page. While a stopped analysis left pages unanalyzed, only
        the documents already closed: the PDF being analyzed may still add
        following pages to its last run of covers (shared by them in shared
        grouping), so saving ends before that run. Analysis goes in page order,
        so this is always a prefix of the page list.
        """
        first=self._resume_index()
        if first is None or self.scan_job_id:
            return self.pages
        if any(page.split for page in self.pages):
            # Only a separator closes a document, also across PDFs.
            return self.pages[:next((i+1 for i in reversed(range(first))
                                     if self.pages[i].effective_state=='separator'),0)]
        start=first
        while start>0 and self.pages[start-1].source==self.pages[first].source:
            start-=1
        cut=start
        previous=None
        for i in range(start,first):
            state=self.pages[i].effective_state
            if state in SKIPPED_STATES:
                continue  # passed over in grouping, so it does not end a run of covers
            if state=='cover_continued':
                state='cover'  # part of the cover in front of it
            if state=='cover' and previous!='cover':
                cut=i
            previous=state
        return self.pages[:cut]

    def _export_problem(self):
        """Why the open workspace cannot be saved yet ('' when it can)."""
        if self.operation=='export':
            return 'Belgeler şu an kaydediliyor.'
        if self.busy:
            return 'Analiz sürüyor; bitince kaydedilebilir.'
        if not self.pages:
            return 'Henüz sayfa yok. PDF ekleyin veya bir tarama açın.'
        if not self._category():
            return 'Kategori seçilmedi. Üst bölümdeki listeden bir kategori seçin.'
        ready=self._export_pages()
        if len(ready)<len(self.pages) and not ready:
            return 'Tarama durdu; henüz tamamlanmış belge yok. Taramaya devam et ile sürdürün.'
        return approval_problem('review',ready,grouping=self.settings.grouping,reviewing=True)

    def analyze(self):
        if self.busy or not self.pages or self._category_missing():
            return
        self.cancel.clear()
        self.operation='analysis'
        self.review_during_analysis=False
        self.resume.clear()
        for page in self.pages:
            page.apply_analysis(type(page)(page.source,page.index,source_signature=page.source_signature))
        self.selected=None
        self.inspected_key=None
        self.page_sort_column=None
        self.page_sort_reverse=False
        self.inspected_number=''
        self.preview_generation+=1
        self.preview_min_generation=self.preview_generation
        self.preview_cache.clear()
        self.preview_data=None
        self.preview_zoom=1.0
        self.preview_layout=None
        self.photo=None
        self.progress.configure(maximum=len(self.pages),value=0)
        self._set_busy(True)
        self._refresh()
        self.page_tree.yview_moveto(0)
        self.source_list.yview_moveto(0)
        self._page_selected()
        self._run_analysis(0)

    def continue_analysis(self):
        """Go on from the first unanalyzed page, keeping earlier results and decisions."""
        start=self._resume_index()
        if self.busy or start is None or self._category_missing():
            return
        if any(page.split!=self.settings.split_text for page in self.pages[:start]):
            # The splitting setting changed: earlier pages were read for other
            # rules. Manual decisions are kept.
            self.analyze()
            return
        self.cancel.clear()
        self.operation='analysis'
        self.review_during_analysis=False
        self.resume.clear()
        self.progress.configure(maximum=len(self.pages),value=start)
        self._set_busy(True)
        self._run_analysis(start)

    def _run_analysis(self,start):
        self.status_var.set('Barkod ve mühürler bu bilgisayarda inceleniyor…')
        # Workers only mutate their own snapshots. User decisions live on the
        # UI thread and are preserved when queued automatic results arrive.
        snapshot=[replace(page) for page in self.pages]
        stamp_threshold=self.settings.stamp_threshold/100
        scan_stamp_threshold=self.settings.scan_stamp_threshold/100
        review_missing_stamp=self.settings.review_missing_stamp
        faint_blue_as_blue=self.settings.faint_blue_as_blue
        review_mixed=self.settings.review_mixed_stamp
        review_plain=self.settings.review_plain_stamp
        pause_setting=self.settings.pause_on_cover_or_review
        duplicate_action=self.settings.duplicate_cover
        separator_barcode=self.settings.separator_barcode
        split=self.settings.split_by_separator
        def work():
            # Whether the document being collected already has pages (splitting only).
            filled=False
            for page in snapshot[:start]:
                filled=page.effective_state!='separator' and (filled or page.effective_state!='cancelled')
            previous=next((p for p in reversed(snapshot[:start]) if p.effective_state not in SKIPPED_STATES),None)
            paused=None
            with PageReader(snapshot,analyze_page,self.cancel,start,stamp_threshold=stamp_threshold,
                            scan_stamp_threshold=scan_stamp_threshold,
                            review_missing_stamp=review_missing_stamp,
                            faint_blue_as_blue=faint_blue_as_blue,
                            separator_barcode=separator_barcode,split=split) as reader:
                for i,page in enumerate(snapshot[start:],start):
                    if self.cancel.is_set():
                        break
                    try:
                        reader.read(i)
                    except Exception as exc:
                        page.state,page.reason='review','Sayfa işlenemedi: '+str(exc)
                        page.split=separator_barcode if split else ''
                    if self.cancel.is_set():
                        break
                    if split:
                        self.events.put(('page',i,page))
                        state=page.effective_state
                        if pause_setting and i+1<len(snapshot) and (state=='review' or state=='separator' and filled):
                            paused=i
                            break
                        filled=state!='separator' and (filled or state!='cancelled')
                        continue
                    apply_stamp_rule(page,review_mixed,review_plain)
                    apply_cover_continuation_rule(snapshot,i)
                    ask=apply_duplicate_rule(snapshot,i,duplicate_action)
                    self.events.put(('page',i,page))
                    if page.first_page_error:
                        self.cancel.set()
                        break
                    if ask:
                        # A second cover of the same Receiving Report: wait for the
                        # user's choice, which also decides the pages after it.
                        paused=i
                        break
                    # Stop at a page that may start a new document: a cover right after a
                    # following page of the same PDF, or a page needing review. The user
                    # can then save and handle (staple) the finished documents.
                    state=page.effective_state
                    if state in SKIPPED_STATES:
                        continue  # passed over: neither a document boundary nor a following page
                    new_cover=(previous is not None and previous.source==page.source
                               and previous.effective_state=='attachment' and state=='cover')
                    if pause_setting and i+1<len(snapshot) and (new_cover or state=='review'
                                                                 or (state=='cover' and not page.number)):
                        paused=i
                        break
                    previous=page
            self.events.put(('analysis_done',self.cancel.is_set() or paused is not None,paused))
        threading.Thread(target=work,daemon=True).start()

    def stop(self):
        if self.busy:
            self.cancel.set()
            self.resume.set()
            self.status_var.set('İşlem durduruluyor…')
            self.stop_btn.configure(state='disabled')

    def approve_cover(self):
        if not self._can_review_selected():
            return
        index=self.selected
        page=self.pages[index]
        self._review_interaction()
        number=self.barcode_var.get().strip()
        if not number:
            messagebox.showwarning('Kapak numarası gerekli','Receiving Report numarasını girin.')
            return
        other=next((i for i,p in enumerate(self.pages) if i!=index and p.effective_state=='cover'
                    and p.number==number),None)
        if other is not None:
            if not messagebox.askyesno('Aynı barkodlu kapak',
                    f'Receiving Report {number} numaralı kapak zaten var (ID {other+1}). Aynı barkoda sahip '
                    'yalnızca bir kapak olabilir; ikinci kapak ayrı bir PDF (_02) olarak kaydedilir.\n\n'
                    'Yine de bu sayfayı kapak yapmak istiyor musunuz?',icon='warning',default='no'):
                return
        elif self.settings.confirm_cover and page.state!='cover' and not messagebox.askyesno('Kapak kararını onaylayın',
                page.reason+'\n\nBu sayfayı kullanıcı kararıyla kapak yapmak istiyor musunuz?'):
            return
        page.manual_barcode=number
        page.decision='cover'
        page.first_page_error=False
        self._decision_changed(index)

    def approve_attachment(self):
        if not self._can_review_selected():
            return
        page=self.pages[self.selected]
        page.decision='attachment'
        self._decision_changed()

    def approve_separator(self):
        if not self._can_review_selected():
            return
        page=self.pages[self.selected]
        page.decision='separator'
        page.first_page_error=False
        self._decision_changed()

    def approve_cover_continued(self):
        if not self._can_review_selected():
            return
        index=self.selected
        page=self.pages[index]
        before=previous_page(self.pages,index)
        if before is None or before.effective_state not in COVER_STATES:
            messagebox.showwarning('Kapak devamı',
                'Bu sayfanın hemen önünde (aynı PDF içinde) bir kapak sayfası yok. Kapağın devamı yalnızca '
                'kapaktan veya kapağın önceki devam sayfasından hemen sonra gelebilir.')
            return
        page.decision='cover_continued'
        page.first_page_error=False
        self._decision_changed(index)

    def approve_cancelled(self):
        if not self._can_review_selected():
            return
        page=self.pages[self.selected]
        page.decision='cancelled'
        page.first_page_error=False
        self._decision_changed()

    def _ask_duplicate(self,page,index):
        """Ask what to do with a second cover of the same Receiving Report: 'remove', 'keep' or '' (later)."""
        dialog=tk.Toplevel(self.root)
        dialog.withdraw()  # shown once centred, without a flash at the default position
        dialog.title('Aynı barkodlu ikinci kapak')
        dialog.configure(bg=WHITE)
        dialog.resizable(False,False)
        dialog.transient(self.root)
        choice=['']
        def choose(value):
            choice[0]=value
            dialog.destroy()
        dialog.protocol('WM_DELETE_WINDOW',lambda:choose(''))
        self.label(dialog,'İptal sayfası bulundu',size=14,bold=True).pack(anchor='w',padx=20,pady=(18,8))
        self.label(dialog,f'ID {index+1} • {Path(page.source).name} • Sayfa {page.index+1}',size=9,
                   color=MUTED).pack(anchor='w',padx=20)
        self.label(dialog,f'Receiving Report {page.number} numaralı kapak bu sayfadan önce zaten var. Aynı barkod '
                   've mavi mühürle ikinci kez geldiği için bu sayfa iptal sayfası sayıldı; aynı barkoda sahip '
                   'yalnızca bir kapak olabilir.\n\nKaldırılan sayfa belgelere eklenmez ve kaydedilmez. Tutulan '
                   'sayfa devam sayfası olarak belgede kalır. Kararı sonra sağdaki panelden değiştirebilirsiniz.',
                   justify='left',wraplength=440).pack(anchor='w',padx=20,pady=(10,14))
        buttons=tk.Frame(dialog,bg=WHITE)
        buttons.pack(fill='x',padx=20,pady=(0,18))
        ttk.Button(buttons,text='Sayfayı kaldır',style='Primary.TButton',
                   command=lambda:choose('remove')).pack(side='left')
        ttk.Button(buttons,text='Devam sayfası olarak tut',command=lambda:choose('keep')).pack(side='left',padx=8)
        ttk.Button(buttons,text='Sonra karar ver',command=lambda:choose('')).pack(side='right')
        self._center(dialog)
        dialog.deiconify()
        dialog.grab_set()
        dialog.focus_set()
        self.root.wait_window(dialog)
        return choice[0]

    def _center(self,dialog):
        """Place a dialog in the middle of the main window, or of the screen when that is not shown."""
        dialog.update_idletasks()
        width,height=dialog.winfo_reqwidth(),dialog.winfo_reqheight()
        if self.root.winfo_viewable() and self.root.state()!='iconic':
            x=self.root.winfo_rootx()+(self.root.winfo_width()-width)//2
            y=self.root.winfo_rooty()+(self.root.winfo_height()-height)//2
        else:
            x=(dialog.winfo_screenwidth()-width)//2
            y=(dialog.winfo_screenheight()-height)//2
        x=max(0,min(x,dialog.winfo_screenwidth()-width))
        y=max(0,min(y,dialog.winfo_screenheight()-height))
        dialog.geometry(f'+{x}+{y}')

    def _prompt_duplicate(self,i):
        """Warn about the undecided second cover at i; True if the user decided it."""
        page=self.pages[i]
        self.page_tree.selection_set(str(i))
        self.page_tree.see(str(i))
        self._page_selected()
        choice=self._ask_duplicate(page,i)
        if not choice:
            return False
        page.decision='cancelled' if choice=='remove' else 'attachment'
        self._decision_changed(i)
        return True

    def _prompt_duplicates(self):
        """Warn about undecided second covers one by one, until the user chooses to decide later."""
        for i,page in enumerate(self.pages):
            if self.closing:
                break
            if page.duplicate_cover and page.state=='review' and not page.decision:
                if not self._prompt_duplicate(i):
                    break

    def reset_decision(self):
        if not self._can_review_selected():
            return
        page=self.pages[self.selected]
        page.decision=''
        page.manual_barcode=''
        self._decision_changed()

    def _decision_changed(self,index=None):
        self._review_interaction()
        index=self.selected if index is None else index
        self._update_row(index,self.pages[index])
        self._refresh_summary()
        self._inspector(reset_barcode=index==self.selected)
        self._save_scan_review()
        self.status_var.set('Sayfa kararı güncellendi; analiz devam ediyor.' if self.operation=='analysis' else
                            'Sayfa kararı güncellendi. Belge grupları yeniden hesaplandı.')
        review=next((i for i,p in enumerate(self.pages) if p.effective_state=='review'),None)
        if review is not None:
            self.page_tree.selection_set(str(review))
            self.page_tree.see(str(review))

    def show_group_pages(self,event=None):
        item=self.group_tree.identify_row(event.y) if event else ''
        groups,_=build_groups(self.pages,self.settings.grouping)
        if item and int(item)<len(groups):
            group=groups[int(item)]
            lines=[f'{Path(p.source).name} • Sayfa {p.index+1}' for p in group.pages]
            messagebox.showinfo(group.number+'.pdf','\n'.join(lines))

    def export(self):
        if self.busy:
            return
        ready=self._export_pages()
        groups,unassigned=build_groups(ready,self.settings.grouping)
        if not groups or unassigned or not self._category():
            messagebox.showwarning('İnceleme tamamlanmadı',self._export_problem() or
                                   'Tüm sayfalar bir belgeye atanmalı ve kapak kararları tamamlanmalı.')
            return
        try:
            self.settings.validate_scan_paths()
            archive_root=local_path(self.settings.archive_dir)
        except (ValueError,OSError) as exc:
            messagebox.showerror('Klasör kullanılamıyor',str(exc))
            return
        job_id=self.scan_job_id
        self._save_scan_review()
        job=self.scan_store.get(job_id)
        category=self._category()
        # A save while analysis is unfinished takes its pages out of the workspace
        # afterwards, so they are neither confused with nor saved again later.
        self.saved_part=list(ready) if len(ready)<len(self.pages) else None
        # Freeze decisions before handing them to the export worker.
        groups,_=build_groups([replace(page) for page in ready],self.settings.grouping)
        self._set_busy(True)
        self.stop_btn.configure(state='disabled')
        self.operation='export'
        self.status_var.set('Belgeler arşiv klasörüne kaydediliyor…')
        def work():
            paths=[]
            folders=[]
            folder=None
            try:
                if job:
                    folder=reserve_archive(archive_root,job['label'],category=category)
                    self.scan_store.update(job_id,status='exporting',archive=str(folder))
                    paths=write_archive(groups,folder,job_id,job['original'],category=category)
                    self.scan_store.finish(job)
                else:
                    if any(page.split for page in ready):
                        # One run of pages across all PDFs: its documents stay together.
                        folder=reserve_archive(archive_root,'Manuel',category=category)
                        folders.append(folder)
                        sources=dict.fromkeys(page.source for group in groups for page in group.pages)
                        paths.extend(write_archive(groups,folder,uuid.uuid4().hex,'; '.join(sources),
                                                   category=category))
                        self.events.put(('archived',paths,job_id))
                        return
                    for source in dict.fromkeys(group.pages[0].source for group in groups):
                        folder=reserve_archive(archive_root,'Manuel',category=category)
                        folders.append(folder)
                        batch=[group for group in groups if group.pages[0].source==source]
                        paths.extend(write_archive(batch,folder,uuid.uuid4().hex,source,category=category))
                self.events.put(('archived',paths,job_id))
            except Exception as exc:
                # A completed on-disk commit must never become an approval
                # candidate again if the final database update was interrupted.
                if job_id and folder and archive_committed(folder,job_id):
                    self.events.put(('archived',paths,job_id))
                    return
                if job_id:
                    try:
                        self.scan_store.update(job_id,status='review',error=str(exc))
                    except Exception:
                        pass  # Keep exporting state for startup recovery.
                else:
                    try:
                        for path in paths:
                            path.unlink(missing_ok=True)
                        for reserved in folders:
                            (reserved/'Arar_onay.json').unlink(missing_ok=True)
                            reserved.rmdir()
                    except OSError as cleanup_error:
                        exc=RuntimeError(str(exc)+'\nKısmi kayıt klasörünü kontrol edin: '+str(cleanup_error))
                self.events.put(('error','Kayıt başarısız: '+str(exc)))
        threading.Thread(target=work,daemon=True).start()

    def show_settings(self):
        if self.busy:
            return
        dialog=tk.Toplevel(self.root)
        dialog.title('Arar • Ayarlar')
        dialog.geometry('720x700')
        dialog.minsize(720,700)
        dialog.resizable(True,True)
        dialog.configure(bg=WHITE)
        dialog.grid_columnconfigure(0,weight=1)
        dialog.grid_rowconfigure(0,weight=1)
        dialog.transient(self.root)
        dialog.grab_set()
        tabs=ttk.Notebook(dialog)
        tabs.grid(row=0,column=0,sticky='nsew',padx=20,pady=(16,0))
        general=tk.Frame(tabs,bg=WHITE)
        separators=tk.Frame(tabs,bg=WHITE)
        accuracy=tk.Frame(tabs,bg=WHITE)
        decisions=tk.Frame(tabs,bg=WHITE)
        examples=tk.Frame(tabs,bg=WHITE)
        scanning=tk.Frame(tabs,bg=WHITE)
        tabs.add(general,text='İşlem ayarları')
        tabs.add(accuracy,text='Mühür doğruluğu')
        tabs.add(decisions,text='Mühür kararları')
        tabs.add(examples,text='Örnek dosyalar')
        tabs.add(scanning,text='Otomatik tarama')
        tabs.add(separators,text='Ayraç')
        category_tab=tk.Frame(tabs,bg=WHITE)
        tabs.add(category_tab,text='Kategoriler')

        self.label(general,'Belge gruplama',size=17,bold=True).pack(anchor='w',padx=20,pady=(18,8))
        grouping=tk.StringVar(value=self.settings.grouping)
        ttk.Radiobutton(general,text='Her yeni kapakta ayrı belge başlat',variable=grouping,value='sequential').pack(anchor='w',padx=20,pady=7)
        self.label(general,'Sayfalar bir sonraki kapağa kadar aynı belgeye eklenir.',
                   size=9,color=MUTED).pack(anchor='w',padx=43)
        ttk.Radiobutton(general,text='Art arda kapaklara ortak devam sayfalarını ekle',variable=grouping,value='shared').pack(anchor='w',padx=20,pady=(16,7))
        self.label(general,'Peş peşe kapaklardan sonraki sayfalar her kapağa eklenir.',
                   size=9,color=MUTED).pack(anchor='w',padx=43)
        self.label(general,'Kapak işaretleme',size=12,bold=True).pack(anchor='w',padx=20,pady=(16,6))
        confirm_cover=tk.BooleanVar(value=self.settings.confirm_cover)
        ttk.Checkbutton(general,text='Kapak olarak işaretlerken onay sor',variable=confirm_cover).pack(anchor='w',padx=20)
        self.label(general,'Tamamlanma bildirimi',size=12,bold=True).pack(anchor='w',padx=20,pady=(12,6))
        notify_done=tk.BooleanVar(value=self.settings.notify_analysis_done)
        ttk.Checkbutton(general,text='Tarama bittiğinde uyarı göster',variable=notify_done).pack(anchor='w',padx=20)
        self.label(general,'Belgeler arası bekleme',size=12,bold=True).pack(anchor='w',padx=20,pady=(12,6))
        pause_new=tk.BooleanVar(value=self.settings.pause_on_cover_or_review)
        ttk.Checkbutton(general,text='Kapak veya kapak olabilecek sayfa bulununca taramayı durdur',variable=pause_new).pack(anchor='w',padx=20)
        self.label(general,'Devam sayfasından sonra kapak ya da inceleme sayfası gelince tarama durur. Tamamlanan '
                   'belgeleri Onayla ve kaydet ile kaydedip zımbalama vb. yapabilir, Taramaya devam et ile sürdürebilirsiniz.',
                   size=9,color=MUTED,justify='left',wraplength=555).pack(anchor='w',padx=20,pady=(4,0))

        def note(parent,text):
            self.label(parent,text,size=9,color=MUTED,justify='left',wraplength=555).pack(anchor='w',padx=20,pady=(4,0))
        self.label(separators,'Ayraç sayfaları',size=17,bold=True).pack(anchor='w',padx=20,pady=(18,8))
        self.label(separators,'Ayraç barkodu veya barkodun içindeki yazı',size=12,bold=True).pack(anchor='w',padx=20,pady=(4,6))
        separator_barcode=tk.StringVar(value=self.settings.separator_barcode)
        ttk.Entry(separators,textvariable=separator_barcode).pack(fill='x',padx=20)
        note(separators,'Barkodunun değerinde bu yazı geçen her sayfa ayraçtır; sayfanın rengi ve üzerindeki diğer '
             'yazılar önemsizdir. Örnek: AYRAC yazarsanız AYRAC-001 ve AYRAC-002 de ayraç olur. En az 3 karakter '
             'girin; birden fazla değeri virgülle ayırın.')
        note(separators,'Boş bırakılırsa hiçbir sayfa kendiliğinden ayraç sayılmaz; boş veya renkli sayfalar da ayraç değildir.')
        self.label(separators,'Belgeleri ayırma',size=12,bold=True).pack(anchor='w',padx=20,pady=(18,6))
        split_by_separator=tk.BooleanVar(value=self.settings.split_by_separator)
        ttk.Checkbutton(separators,text='PDF\'leri kapağa göre değil, ayraç sayfasına göre ayır',
                        variable=split_by_separator).pack(anchor='w',padx=20)
        note(separators,'Açıkken ayraç gelinceye veya PDF\'ler bitinceye kadar tüm sayfalar, tarandıkları sırayla '
             've değiştirilmeden aynı dosyaya kaydedilir. Arada ayraç yoksa listedeki farklı PDF\'ler de birleşir. '
             'Kapak, mühür ve belge gruplama kuralları uygulanmaz.')
        note(separators,'Dosya adı, belgedeki ilk Receiving Report numarasıdır; numara yoksa Belge_001, Belge_002… '
             'verilir. Otomatik klasör izlemede her tarama dosyası kendi içinde ayrılır.')
        self.label(separators,'Görünürlük',size=12,bold=True).pack(anchor='w',padx=20,pady=(18,6))
        show_separators=tk.BooleanVar(value=self.settings.show_separators)
        ttk.Checkbutton(separators,text='Ayraç sayfalarını sayfa listesinde ve önizlemede göster',
                        variable=show_separators).pack(anchor='w',padx=20)
        note(separators,'Ayraç sayfaları belgelere eklenmez ve hiçbir zaman kaydedilmez. Bu seçenek yalnızca '
             'görünmelerini belirler.')
        note(separators,'Ayraç barkodunu veya ayırma seçeneğini değiştirdikten sonra analizi yeniden başlatın. '
             'Analizi bitmiş taramalar analiz edildikleri ayarla kaydedilir.')

        self.label(accuracy,'Mühür eşleşme eşiği',size=17,bold=True).pack(anchor='w',padx=20,pady=(18,12))
        review_missing=tk.BooleanVar(value=self.settings.review_missing_stamp)
        ttk.Checkbutton(accuracy,text='Mühür bulunamazsa kullanıcı incelemesine al',variable=review_missing).pack(anchor='w',padx=20,pady=(0,8))
        self.label(accuracy,'Kapalıysa mühür bulunmayan Receiving Report sayfaları devam sayfası adayı olur.\n'
                   'İlk sayfada hem Receiving Report barkodu hem mühür yoksa hata gösterilir.',
                   size=9,color=MUTED,justify='left').pack(anchor='w',padx=20,pady=(0,12))
        stamp_value=tk.StringVar(value=str(self.settings.stamp_threshold))
        scan_value=tk.StringVar(value=str(self.settings.scan_stamp_threshold))
        for text,variable in (('PDF içindeki mühürler',stamp_value),('Taranmış sayfalardaki mühürler',scan_value)):
            row=tk.Frame(accuracy,bg=WHITE)
            row.pack(fill='x',padx=20,pady=6)
            self.label(row,text).pack(side='left')
            self.label(row,'/ 100').pack(side='right',padx=(6,0))
            ttk.Spinbox(row,from_=50,to=99,increment=1,width=5,textvariable=variable).pack(side='right')
        for explanation in (
            'Mühürler yuvarlak halka şekliyle bulunur; bu değerler halkanın ne kadar belirgin ve '
            'tamamlanmış olması gerektiğini belirler. Varsayılanlar ayarlı değerlerdir; %85 doğru '
            'sonuç garantisi anlamına gelmez.',
            'Taranmış sayfalardaki mühürler (varsayılan 74): Sayfanın tamamı tek bir görüntü olan '
            'PDF’lerde (tarayıcı çıktısı) kullanılır.',
            'PDF içindeki mühürler (varsayılan 85): Metin ve ayrı görsellerden oluşan PDF’lerde '
            'kullanılır. Program PDF’nin yapısına göre hangisinin geçerli olduğunu seçer.',
            'Düşük değer silik veya eksik basılmış halkaları da kabul eder; yanlış eşleşmeler artabilir. '
            'Yüksek değer daha belirgin halka ister; soluk mühürler kaçabilir. Mavi, siyah ve soluk '
            'renk ayrımı ayrıca yapılır.',
            'Değişiklikleri kaydettikten sonra analizi yeniden başlatın.',
        ):
            self.label(accuracy,explanation,size=9,color=MUTED,justify='left',wraplength=555,
                       anchor='w').pack(anchor='w',padx=20,pady=4)

        self.label(decisions,'Siyah / soluk ve karışık mühürler',size=17,bold=True).pack(anchor='w',padx=20,pady=(18,10))
        faint_blue=tk.BooleanVar(value=self.settings.faint_blue_as_blue)
        ttk.Checkbutton(decisions,text='Soluk mavi mühürleri mavi olarak işle',variable=faint_blue).pack(anchor='w',padx=20,pady=3)
        self.label(decisions,'Açıkken mavi renk içeren soluk mühürler de mavi sayılır. Siyah ve gri mühürler '
                   'mavi sayılmaz. PDF içindeki ve taranmış mühürlerde geçerlidir. Kaydettikten sonra analizi yeniden başlatın.',
                   size=9,color=MUTED,justify='left',wraplength=555).pack(anchor='w',padx=20,pady=(4,10))
        self.label(decisions,'Yalnızca mavi mühürlü Receiving Report sayfası otomatik kapak olur ve yeni bir belge başlatır.',
                   size=9,color=MUTED,justify='left',wraplength=555).pack(anchor='w',padx=20,pady=(0,8))
        review_mixed=tk.BooleanVar(value=self.settings.review_mixed_stamp)
        review_plain=tk.BooleanVar(value=self.settings.review_plain_stamp)
        ttk.Checkbutton(decisions,text='Mavi + renksiz mühür birlikteyse incelemeye al',variable=review_mixed).pack(anchor='w',padx=20,pady=3)
        ttk.Checkbutton(decisions,text='Yalnızca renksiz mühür varsa incelemeye al',variable=review_plain).pack(anchor='w',padx=20,pady=3)
        self.label(decisions,'Receiving Report barkodu olan sayfa için geçerlidir. Açık seçenekte kapak olup olmadığı '
                   'sağdaki panelden sorulur; analiz beklemeden devam eder. Kapalı seçenekte sayfa doğrudan devam '
                   'sayfası olur. İlk sayfada hem Receiving Report barkodu hem mühür bulunamazsa hata gösterilir '
                   've analiz durur. Kaydettikten sonra analizi yeniden başlatın.',size=9,color=MUTED,
                   justify='left',wraplength=555).pack(anchor='w',padx=20,pady=(6,12))
        self.label(decisions,'Aynı barkodlu ikinci kapak (iptal sayfası)',size=12,bold=True).pack(anchor='w',padx=20,pady=(4,6))
        duplicate_cover=tk.StringVar(value=self.settings.duplicate_cover)
        for text,value in (('Her seferinde uyar ve sor','ask'),
                           ('Otomatik kaldır (belgelere eklenmez, kaydedilmez)','remove'),
                           ('Otomatik tut (devam sayfası olarak belgede kalır)','keep')):
            ttk.Radiobutton(decisions,text=text,variable=duplicate_cover,value=value).pack(anchor='w',padx=20,pady=2)
        self.label(decisions,'Aynı Receiving Report barkodu ve mavi mühürle ikinci kez gelen sayfa iptal sayfası '
                   'sayılır; aynı barkoda sahip yalnızca bir kapak olabilir. Sor seçeneğinde analiz o sayfada durur '
                   've ne yapılacağı sorulur. Kaydettikten sonra analizi yeniden başlatın.',size=9,color=MUTED,
                   justify='left',wraplength=555).pack(anchor='w',padx=20,pady=(4,12))

        self.label(examples,'Örnek PDF klasörü',size=17,bold=True).pack(anchor='w',padx=20,pady=(18,12))
        examples_dir=tk.StringVar(value=self.settings.examples_dir)
        ttk.Entry(examples,textvariable=examples_dir,state='readonly').pack(fill='x',padx=20,pady=6)
        def choose_examples():
            chosen=filedialog.askdirectory(title='Örnek PDF klasörünü seçin',parent=dialog)
            if chosen:
                try:
                    folder=local_path(chosen,must_exist=True)
                    if not folder.is_dir():
                        raise ValueError('Seçilen konum bir klasör değil.')
                    examples_dir.set(str(folder))
                except (OSError,ValueError) as exc:
                    messagebox.showerror('Klasör kullanılamıyor',str(exc),parent=dialog)
        folder_buttons=tk.Frame(examples,bg=WHITE)
        folder_buttons.pack(anchor='w',padx=20,pady=6)
        ttk.Button(folder_buttons,text='Klasör seç',command=choose_examples).pack(side='left')
        ttk.Button(folder_buttons,text='Seçimi temizle',command=lambda:examples_dir.set('')).pack(side='left',padx=8)
        self.label(examples,'Örnekleri aç düğmesi bu klasördeki ve alt klasörlerdeki PDF’leri açar.\n'
                   'Bu bilgisayardaki veya ağdaki paylaşılan bir klasör seçilebilir.',
                   size=9,color=MUTED,justify='left').pack(anchor='w',padx=20,pady=12)

        self.label(scanning,'Tarama klasörleri',size=17,bold=True).pack(anchor='w',padx=20,pady=(18,12))
        auto_watch=tk.BooleanVar(value=self.settings.auto_watch)
        ttk.Checkbutton(scanning,text='Otomatik klasör izlemeyi aç',variable=auto_watch).pack(anchor='w',padx=20,pady=(0,8))
        auto_save=tk.BooleanVar(value=self.settings.auto_save_scans)
        ttk.Checkbutton(scanning,text='İnceleme gerekmeyen otomatik taramaları kaydet',variable=auto_save).pack(anchor='w',padx=20,pady=(0,8))
        input_dirs=list(self.settings.input_dirs)
        folder_categories=dict(self.settings.input_categories)
        categories=[[name,name] for name in self.settings.categories]   # [saved name, name now]
        archive_dir=tk.StringVar(value=self.settings.archive_dir)
        def choose_scan_folder(variable,title):
            chosen=filedialog.askdirectory(title=title,parent=dialog)
            if chosen:
                try:
                    variable.set(str(local_path(chosen,must_exist=True)))
                except (ValueError,OSError) as exc:
                    messagebox.showerror('Klasör kullanılamıyor',str(exc),parent=dialog)
        self.label(scanning,'Giriş klasörleri',bold=True).pack(anchor='w',padx=20,pady=(6,4))
        folder_frame=tk.Frame(scanning,bg=WHITE)
        folder_frame.pack(fill='x',padx=20)
        folder_tree=ttk.Treeview(folder_frame,columns=('number','path','category'),show='headings',height=3,selectmode='extended')
        folder_tree.heading('number',text='No')
        folder_tree.heading('path',text='Klasör konumu')
        folder_tree.column('number',width=42,stretch=False,anchor='center')
        folder_tree.column('path',width=400,minwidth=100)
        folder_tree.heading('category',text='Kategori')
        folder_tree.column('category',width=135,minwidth=80,stretch=False)
        folder_tree.pack(side='left',fill='x',expand=True)
        folder_scroll=ttk.Scrollbar(folder_frame,orient='vertical',command=folder_tree.yview)
        folder_scroll.pack(side='right',fill='y')
        folder_tree.configure(yscrollcommand=folder_scroll.set)
        def refresh_input_dirs():
            folder_tree.delete(*folder_tree.get_children())
            for index,value in enumerate(input_dirs):
                folder_tree.insert('','end',iid=str(index),values=(f'{index+1}.',value,folder_categories.get(value,'—')))
        def edit_input_dir(change=False):
            selection=folder_tree.selection()
            if change and len(selection)!=1:
                return
            chosen=filedialog.askdirectory(title='Giriş klasörünü seçin',parent=dialog)
            if not chosen:
                return
            try:
                folder=local_path(chosen,must_exist=True)
                index=int(selection[0]) if change else len(input_dirs)
                if any(local_path(value)==folder for i,value in enumerate(input_dirs) if i!=index):
                    raise ValueError('Bu klasör zaten listede.')
                if not folder.is_dir():
                    raise ValueError('Seçilen konum bir klasör değil.')
                if change:
                    if input_dirs[index] in folder_categories:
                        folder_categories[str(folder)]=folder_categories.pop(input_dirs[index])
                    input_dirs[index]=str(folder)
                else:
                    input_dirs.append(str(folder))
                refresh_input_dirs()
                folder_tree.selection_set(str(index))
                folder_tree.see(str(index))
            except (ValueError,OSError) as exc:
                messagebox.showerror('Giriş klasörü eklenemedi',str(exc),parent=dialog)
        def remove_input_dirs():
            for index in sorted((int(item) for item in folder_tree.selection()),reverse=True):
                folder_categories.pop(input_dirs.pop(index),None)
            refresh_input_dirs()
        refresh_input_dirs()
        folder_actions=tk.Frame(scanning,bg=WHITE)
        folder_actions.pack(anchor='w',padx=20,pady=6)
        ttk.Button(folder_actions,text='Klasör ekle',command=edit_input_dir).pack(side='left')
        ttk.Button(folder_actions,text='Değiştir',command=lambda:edit_input_dir(True)).pack(side='left',padx=6)
        ttk.Button(folder_actions,text='Seçileni kaldır',command=remove_input_dirs).pack(side='left')
        def set_folder_category(event=None):
            index=folder_category.current()
            folder_category.set('Kategori ata…')
            folder_category.selection_clear()
            selection=folder_tree.selection()
            if not selection:
                messagebox.showinfo('Klasör seçilmedi','Önce listeden bir veya daha fazla giriş klasörü seçin.',parent=dialog)
                return
            for item in selection:
                folder=input_dirs[int(item)]
                if index==0:
                    folder_categories.pop(folder,None)
                else:
                    folder_categories[folder]=categories[index-1][1]
            refresh_input_dirs()
            folder_tree.selection_set(selection)
        folder_category=ttk.Combobox(folder_actions,state='readonly',width=20,
            postcommand=lambda:folder_category.configure(values=['Atamayı kaldır',*(name for _,name in categories)]))
        folder_category.set('Kategori ata…')
        folder_category.bind('<<ComboboxSelected>>',set_folder_category)
        folder_category.bind('<MouseWheel>',lambda event:'break')
        folder_category.pack(side='left',padx=(14,0))
        self.label(scanning,'Ana arşiv klasörü',bold=True).pack(anchor='w',padx=20,pady=(6,4))
        row=tk.Frame(scanning,bg=WHITE)
        row.pack(fill='x',padx=20)
        ttk.Entry(row,textvariable=archive_dir,state='readonly').pack(side='left',fill='x',expand=True)
        ttk.Button(row,text='Seç',command=lambda:choose_scan_folder(archive_dir,'Ana arşiv klasörü')).pack(side='left',padx=(6,0))
        self.label(scanning,'Bu bilgisayardan veya ağdaki paylaşımlardan (\\\\sunucu\\klasör) istediğiniz kadar '
                   'giriş klasörü ekleyin. Numara sırasına göre Tarama_1, '
                   'Tarama_2… olarak izlenir ve arşivlenir. Alt klasörler izlenmez; mevcut PDF’ler de alınır. '
                   'Tarayıcı renkli, çok sayfalı PDF kaydetmelidir. Kategori atanan klasörün taramaları '
                   'onu, diğerleri ana ekranda seçileni alır.\n\n'
                   'Otomatik kayıt için kategori belli ve tüm sayfalar belgelere atanmış olmalıdır; diğerleri '
                   'onayınızı bekler. Giriş ve arşiv klasörleri ayrı olmalıdır.',
                   size=9,color=MUTED,justify='left',wraplength=630).pack(anchor='w',padx=20,pady=10)

        self.label(category_tab,'Kategoriler',size=17,bold=True).pack(anchor='w',padx=20,pady=(18,8))
        self.label(category_tab,'Elle eklenen PDF’lerde taramayı başlatmadan önce ana ekrandan bu kategorilerden biri seçilir.',
                   size=9,color=MUTED).pack(anchor='w',padx=20,pady=(0,12))
        category_name=tk.StringVar()
        entry_row=tk.Frame(category_tab,bg=WHITE)
        entry_row.pack(fill='x',padx=20)
        category_entry=ttk.Entry(entry_row,textvariable=category_name)
        category_entry.pack(side='left',fill='x',expand=True)
        category_list=tk.Listbox(category_tab,height=9,font=('Segoe UI',10),bg=WHITE,fg=TEXT,selectbackground='#d9eef0',
                                 selectforeground=NAVY,borderwidth=0,highlightthickness=1,highlightbackground=LINE,
                                 exportselection=False)
        def refresh_categories(select=None):
            category_list.delete(0,'end')
            for _,name in categories:
                category_list.insert('end',name)
            if select is not None:
                category_list.selection_set(select)
                category_list.see(select)
            refresh_input_dirs()
        def store_category(change=False):
            selection=category_list.curselection()
            if change and not selection:
                messagebox.showinfo('Kategori seçilmedi','Adını değiştirmek için listeden bir kategori seçin.',parent=dialog)
                return
            name=category_name.get().strip()
            names=[now for _,now in categories]
            index=selection[0] if change else len(names)
            names[index:index+1]=[name]
            try:
                check_categories(names)
            except ValueError as exc:
                messagebox.showerror('Kategori kullanılamıyor',str(exc),parent=dialog)
                return
            if change:
                for folder,used in folder_categories.items():
                    if used==categories[index][1]:
                        folder_categories[folder]=name
                categories[index][1]=name
            else:
                categories.append([None,name])
                category_name.set('')
            refresh_categories(index)
        def remove_category():
            selection=category_list.curselection()
            if not selection:
                return
            if len(categories)==1:
                messagebox.showinfo('Kategori kaldırılamadı','En az bir kategori olmalıdır.',parent=dialog)
                return
            _,name=categories.pop(selection[0])
            for folder in [folder for folder,used in folder_categories.items() if used==name]:
                del folder_categories[folder]
            category_name.set('')
            refresh_categories()
        ttk.Button(entry_row,text='Ekle',command=store_category).pack(side='left',padx=(6,0))
        ttk.Button(entry_row,text='Adını değiştir',command=lambda:store_category(True)).pack(side='left',padx=(6,0))
        category_entry.bind('<Return>',lambda event:store_category())
        category_list.pack(fill='x',padx=20,pady=(10,6))
        category_list.bind('<<ListboxSelect>>',lambda event:category_list.curselection() and
                           category_name.set(categories[category_list.curselection()[0]][1]))
        ttk.Button(category_tab,text='Seçileni kaldır',command=remove_category).pack(anchor='w',padx=20)
        self.label(category_tab,'Kategori, kaydedilen PDF’in adına (ör. THAEK12026124_Fatura.pdf), günün arşiv klasörü içindeki '
                   'kategori klasörüne ve kayıt bilgileri dosyalarına yazılır.\n\n'
                   'Ad değişikliği ve kaldırma yalnızca sonraki kayıtları etkiler; arşivdeki belgeler değişmez. '
                   'Otomatik taramaların kategorisi Otomatik tarama bölümünde giriş klasörüne atanır veya ana ekrandan seçilir.',
                   size=9,color=MUTED,justify='left',wraplength=630).pack(anchor='w',padx=20,pady=12)
        refresh_categories()

        def save():
            try:
                try:
                    stamp=int(stamp_value.get())
                    scan=int(scan_value.get())
                except ValueError:
                    raise ValueError('Mühür eşleşme eşikleri 50–99 arasında tam sayı olmalıdır.') from None
                if not 50<=stamp<=99 or not 50<=scan<=99:
                    raise ValueError('Mühür eşleşme eşikleri 50–99 arasında tam sayı olmalıdır.')
                updated=replace(self.settings,grouping=grouping.get(),confirm_cover=confirm_cover.get(),
                    notify_analysis_done=notify_done.get(),pause_on_cover_or_review=pause_new.get(),stamp_threshold=stamp,
                    scan_stamp_threshold=scan,
                    faint_blue_as_blue=faint_blue.get(),show_separators=show_separators.get(),
                    separator_barcode=separator_barcode.get().strip(),split_by_separator=split_by_separator.get(),
                    duplicate_cover=duplicate_cover.get(),
                    review_missing_stamp=review_missing.get(),
                    review_mixed_stamp=review_mixed.get(),review_plain_stamp=review_plain.get(),
                    examples_dir=examples_dir.get(),
                    auto_watch=auto_watch.get(),auto_save_scans=auto_save.get(),input_dirs=list(input_dirs),
                    archive_dir=archive_dir.get(),categories=[name for _,name in categories],
                    input_categories=dict(folder_categories))
                updated.save()
            except (OSError,ValueError) as exc:
                messagebox.showerror('Ayarlar kaydedilemedi',str(exc),parent=dialog)
                return
            if updated.grouping!=self.settings.grouping:
                self.scan_problems.clear()  # Cached save problems depend on the grouping.
            reanalyze=(self.pages and (updated.separator_barcode,updated.split_by_separator)!=
                       (self.settings.separator_barcode,self.settings.split_by_separator))
            rows_changed=updated.show_separators!=self.settings.show_separators
            self.settings=updated
            # The current choices follow a renamed category and end with a removed one.
            current=lambda name:dict(categories).get(name,name if name in updated.categories else '')
            self.manual_category=current(self.manual_category)
            self.scan_worker.category=current(self.scan_worker.category)
            self._show_category()
            dialog.destroy()
            if rows_changed:
                self._refresh()
            self._refresh_summary()
            self.status_var.set('Ayarlar kaydedildi.'+(' Ayraç ayarı için analizi yeniden başlatın.' if reanalyze else ''))
        def restore_defaults():
            defaults=Settings()
            input_dirs.clear()
            folder_categories.clear()
            saved_names=self.settings.categories
            categories[:]=[[name if name in saved_names else None,name] for name in defaults.categories]
            refresh_categories()
            for variable,value in (
                (grouping,defaults.grouping),(confirm_cover,defaults.confirm_cover),
                (notify_done,defaults.notify_analysis_done),(pause_new,defaults.pause_on_cover_or_review),
                (review_missing,defaults.review_missing_stamp),
                (faint_blue,defaults.faint_blue_as_blue),
                (show_separators,defaults.show_separators),
                (separator_barcode,defaults.separator_barcode),(split_by_separator,defaults.split_by_separator),
                (duplicate_cover,defaults.duplicate_cover),
                (review_mixed,defaults.review_mixed_stamp),(review_plain,defaults.review_plain_stamp),
                (stamp_value,defaults.stamp_threshold),(scan_value,defaults.scan_stamp_threshold),
                (examples_dir,defaults.examples_dir),
                (auto_watch,defaults.auto_watch),
                (auto_save,defaults.auto_save_scans),
                (archive_dir,defaults.archive_dir),
            ):
                variable.set(value)
        actions=tk.Frame(dialog,bg=WHITE)
        actions.grid(row=1,column=0,sticky='ew',padx=20,pady=(14,18))
        actions.grid_columnconfigure(0,weight=1)
        actions.grid_columnconfigure(1,weight=1)
        self.label(actions,'Varsayılanlar ekrana uygulanır. Kalıcı olması için ayarları kaydedin.',
                   size=9,color=MUTED,wraplength=560,justify='left').grid(row=0,column=0,columnspan=2,sticky='w',pady=(0,10))
        style=ttk.Style(dialog)
        style.configure('Settings.TButton',font=('Segoe UI',10),padding=(20,12))
        style.configure('Settings.Primary.TButton',font=('Segoe UI',10,'bold'),padding=(20,12))
        ttk.Button(actions,text='Varsayılana dön',style='Settings.TButton',width=18,
                   command=restore_defaults).grid(row=1,column=0,sticky='w')
        ttk.Button(actions,text='Ayarları kaydet',style='Settings.Primary.TButton',width=18,
                   command=save).grid(row=1,column=1,sticky='e')

    def _poll(self):
        self.poll_after=None
        if self.closing:
            return
        try:
            for _ in range(40):
                event=self.events.get_nowait()
                kind=event[0]
                if kind=='scan_queue':
                    self._refresh_scan_queue()
                elif kind=='watch_status':
                    self.watch_error=event[1]
                elif kind=='scan_progress':
                    self.scan_progress[event[1]]=event[2:]
                    self._refresh_scan_queue()
                elif kind=='scan_ready':
                    self.scan_problems.pop(event[1],None)
                    self._refresh_scan_queue()
                    job=self.scan_store.get(event[1])
                    if job and job['status'] in ('review','error') and not self.pages:
                        self.scan_auto_open=True
                elif kind=='scan_saved':
                    self._refresh_scan_queue()
                    if not self.pages and not self.busy:
                        self.status_var.set(f'{event[3]} PDF otomatik arşivlendi: '+event[2])
                elif kind=='batch_archived':
                    self._set_busy(False)
                    saved,failed,skipped=event[1:]
                    if self.scan_job_id in {job_id for job_id,_,_ in saved}:
                        self.scan_job_id=None
                        self.clear_files()
                    self.scan_auto_open=True
                    self._refresh_scan_queue()
                    count=sum(pdfs for _,_,pdfs in saved)
                    self.status_var.set(f'{len(saved)} tarama onaylandı, {count} PDF arşive kaydedildi: '+self.settings.archive_dir)
                    lines=[f'{len(saved)} tarama onaylandı, {count} PDF kaydedildi.\n\n{self.settings.archive_dir}']
                    if failed:
                        lines.append('Kaydedilemeyen (incelemeye döndü):\n'+'\n'.join('• '+item for item in failed))
                    if skipped:
                        lines.append(f'Atlanan ({len(skipped)}) seçili taramalar listede bekliyor.')
                    (messagebox.showwarning if failed else messagebox.showinfo)(
                        'Seçili taramalar kaydedildi','\n\n'.join(lines),parent=self.root)
                elif kind=='archived':
                    self._set_busy(False)
                    paths,job_id=event[1:]
                    count=sum(path.suffix.lower()=='.pdf' for path in paths)
                    locations='\n'.join(dict.fromkeys(str(path.parent) for path in paths))
                    if job_id:
                        self.scan_job_id=None
                        self.clear_files()
                        self.scan_auto_open=True
                    elif self.saved_part:
                        self._remove_pages(self.saved_part)
                    self.saved_part=None
                    self._refresh_scan_queue()
                    self.status_var.set(f'{count} PDF arşive kaydedildi: '+locations)
                    messagebox.showinfo('Belgeler kaydedildi',f'{count} PDF kaydedildi.\n\n'+locations,parent=self.root)
                elif kind=='imported':
                    self.pages.extend(event[1])
                    self.sources=list(dict.fromkeys(p.source for p in self.pages))
                    self._set_busy(False)
                    self._refresh()
                    self.status_var.set(f'{len(event[1])} sayfa eklendi. Analizi başlatabilirsiniz.')
                    if event[2]:
                        messagebox.showwarning('Bazı dosyalar açılamadı','\n'.join(event[2]))
                elif kind=='page':
                    _,i,result=event
                    page=self.pages[i]
                    page.apply_analysis(result)
                    self._update_row(i,page)
                    self.progress.configure(value=i+1)
                    self.status_var.set(f'{i+1} / {len(self.pages)} sayfa incelendi • {Path(page.source).name}')
                    self._refresh_summary()
                    if self.selected==i:
                        self._inspector()
                        self._draw_preview()
                    if page.first_page_error:
                        self.page_tree.selection_set(str(i))
                        self.page_tree.see(str(i))
                        self._page_selected()
                        messagebox.showerror('İlk sayfa kontrolü',Path(page.source).name+'\n\n'+page.reason,parent=self.root)
                elif kind=='analysis_done':
                    self._set_busy(False)
                    self._save_scan_review()
                    self._refresh_summary()
                    paused=event[2] if len(event)>2 else None
                    self.status_var.set('Tarama durduruldu. Taramaya devam et ile kalan sayfaları işleyebilirsiniz.'
                                        if event[1] else 'Analiz tamamlandı. İnceleme bekleyen sayfaları kontrol edin.')
                    review=paused if paused is not None else next(
                        (i for i,p in enumerate(self.pages) if p.effective_state=='review'),None)
                    if (review is not None and self.page_tree.exists(str(review))
                            and (paused is not None or not self.review_during_analysis)):
                        self.page_tree.selection_set(str(review))
                        self.page_tree.see(str(review))
                    if (paused is not None and not self.closing and self.pages[paused].duplicate_cover
                            and not self.pages[paused].decision):
                        # Whatever the answer, even "decide later", analysis goes on.
                        self._prompt_duplicate(paused)
                        if self._resume_index() is not None:
                            self.continue_analysis()
                        else:
                            self.status_var.set('Analiz tamamlandı. İnceleme bekleyen sayfaları kontrol edin.')
                        continue
                    if paused is not None and not self.closing and self.pages[paused].effective_state=='separator':
                        messagebox.showinfo('Tarama durduruldu',
                            'Ayraç sayfası bulundu; önceki belge tamamlandı. Onayla ve kaydet ile kaydedebilir, '
                            'Taramaya devam et ile sürdürebilirsiniz.',parent=self.root)
                    elif paused is not None and not self.closing:
                        messagebox.showinfo('Tarama durduruldu',
                            'Tarama sırasında kapak sayfası veya kapak olabilecek bir sayfa bulundu; tarama durduruldu.'
                            '\n\nTaramaya devam et düğmesine basarak devam ettirebilirsiniz.',parent=self.root)
                    if not event[1] and self.settings.notify_analysis_done and not self.scan_job_id:
                        count=sum(p.effective_state=='review' for p in self.pages)
                        messagebox.showinfo('Tarama bitti',
                            f'{len(self.pages)} PDF sayfasının barkod ve mühür analizi tamamlandı.\n\n'
                            f'İnceleme bekleyen sayfa: {count}',parent=self.root)
                elif kind=='preview':
                    _,generation,key,data=event
                    if key[0] not in self.sources or generation<self.preview_min_generation:
                        continue
                    self.preview_cache[key]=data
                    while len(self.preview_cache)>4:
                        self.preview_cache.popitem(last=False)
                    if generation==self.preview_generation:
                        self.preview_data=data
                        self._draw_preview()
                elif kind=='preview_error':
                    if event[1]==self.preview_generation:
                        self._draw_preview('Önizleme açılamadı: '+event[2])
                elif kind=='error':
                    self.saved_part=None
                    self._set_busy(False)
                    self.status_var.set(event[1])
                    messagebox.showerror('İşlem tamamlanamadı',event[1])
        except queue.Empty:
            pass
        self.poll_after=self.root.after(80,self._poll)

    def close(self):
        if self.operation=='export':
            messagebox.showinfo('Belgeler kaydediliyor','Kayıt tamamlandığında uygulamayı kapatabilirsiniz.')
            return
        if self.busy and not messagebox.askyesno('İşlem sürüyor','İşlemi sonlandırıp uygulamayı kapatmak istiyor musunuz?'):
            return
        self.closing=True
        self._save_scan_review()
        self.scan_worker.stop.set()
        self.cancel.set()
        self.resume.set()
        for timer in (self.poll_after,self.debounce,self.scan_after):
            if timer:
                self.root.after_cancel(timer)
        self.root.destroy()
        shutdown()


def main():
    if sys.platform=='win32':
        # Without its own identity the taskbar shows Python's icon. Setup.cs
        # writes the same value to the shortcuts so that pinned ones group.
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('ZORKAS.Arar')
    root=tk.Tk()
    ArarApp(root)
    root.mainloop()
