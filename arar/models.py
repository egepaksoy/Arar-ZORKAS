# Arar — Geliştiren: ZORKAS A.Ş.
from dataclasses import dataclass, field, asdict
from pathlib import Path
import json
import re
from .exporter import safe_filename
from .offline import local_path

ROOT = Path(__file__).resolve().parent.parent
# What to do with a second blue-stamped cover of the same Receiving Report:
# ask the user, remove it (cancelled page, never saved) or keep it as a
# following page.
DUPLICATE_ACTIONS = ('ask', 'remove', 'keep')
# Pages that belong to no document and are never saved.
SKIPPED_STATES = ('separator', 'cancelled')
# A cover and the further pages of that same cover ('cover_continued').
COVER_STATES = ('cover', 'cover_continued')


_ASCII = str.maketrans('ÇĞİIÖŞÜ', 'CGIIOSU')


def _plain(text):
    """Upper case without Turkish letters or spaces: barcodes hold neither, typed settings may."""
    return ''.join(text.replace('i', 'I').replace('ı', 'I').upper().translate(_ASCII).split())


def separator_texts(value):
    """The separate texts of the separator barcode setting (comma or semicolon between them)."""
    return [part.strip() for part in re.split('[,;]', value) if part.strip()]


def separator_match(value, setting):
    """Whether a barcode value contains one of the separator texts in the setting."""
    return any(_plain(text) in _plain(value) for text in separator_texts(setting))


def check_separator(text, split):
    if any(len(_plain(part)) < 3 for part in separator_texts(text)):
        raise ValueError('Ayraç barkodu yazısı en az 3 karakter olmalıdır; daha kısa bir yazı başka barkodlarda da geçebilir.')
    if split and not separator_texts(text):
        raise ValueError('Ayraca göre ayırmak için ayraç barkodunu veya içindeki yazıyı girin.')


def check_categories(names):
    """Category names become folder names and part of file names, so they must be usable as such."""
    if not isinstance(names, list) or any(not isinstance(name, str) for name in names) or not names:
        raise ValueError('En az bir kategori olmalıdır.')
    for name in names:
        if not name.strip():
            raise ValueError('Kategori adı boş olamaz.')
        if len(name) > 40:
            raise ValueError('Kategori adı en fazla 40 karakter olabilir: '+name)
        if safe_filename(name) != name:
            raise ValueError('Kategori adı klasör ve dosya adında kullanılır; < > : " / \\ | ? * karakterlerini '
                             'içeremez, nokta veya boşlukla başlayıp bitemez: '+name)
    if len({name.casefold() for name in names}) != len(names):
        raise ValueError('Aynı kategori adı birden fazla kez kullanılamaz.')


@dataclass
class Settings:
    grouping: str = 'shared'
    confirm_cover: bool = True
    notify_analysis_done: bool = True
    pause_on_cover_or_review: bool = False
    stamp_threshold: int = 85
    scan_stamp_threshold: int = 74
    faint_blue_as_blue: bool = False
    review_missing_stamp: bool = True
    review_mixed_stamp: bool = True
    review_plain_stamp: bool = True
    show_separators: bool = False
    # Text inside the barcode of separator pages. Only such pages are separators;
    # when it is empty, no page is one unless the user marks it.
    separator_barcode: str = ''
    split_by_separator: bool = False  # documents end at separators, not at covers
    duplicate_cover: str = 'ask'
    examples_dir: str = ''
    auto_watch: bool = False
    auto_save_scans: bool = False
    input_dirs: list[str] = field(default_factory=list)
    archive_dir: str = str(ROOT / 'Arşiv')
    categories: list[str] = field(default_factory=lambda: ['Kategori 1', 'Kategori 2', 'Kategori 3'])
    # Input folder (as written in input_dirs) -> category of the scans taken from it.
    input_categories: dict[str, str] = field(default_factory=dict)

    @classmethod
    def load(cls):
        try:
            data = json.loads((ROOT / '.arar' / 'settings.json').read_text(encoding='utf-8'))
            if 'input_dirs' not in data:
                # Preserve old installations' folder order without device names.
                data['input_dirs']=[]
                for key in ('canon_input_dir','kodak_input_dir'):
                    value=data.get(key)
                    if value and str(local_path(value)) not in data['input_dirs']:
                        data['input_dirs'].append(str(local_path(value)))
            # Settings that were removed (other barcodes, stamp position
            # rules) are ignored; their behaviour is now fixed.
            settings = cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})
            if settings.grouping not in ('shared', 'sequential'):
                settings.grouping = 'shared'
            if settings.duplicate_cover not in DUPLICATE_ACTIONS:
                settings.duplicate_cover = 'ask'
            settings.confirm_cover = bool(settings.confirm_cover)
            settings.notify_analysis_done = bool(settings.notify_analysis_done)
            settings.pause_on_cover_or_review = bool(settings.pause_on_cover_or_review)
            settings.review_missing_stamp = bool(settings.review_missing_stamp)
            settings.review_mixed_stamp = bool(settings.review_mixed_stamp)
            settings.review_plain_stamp = bool(settings.review_plain_stamp)
            settings.faint_blue_as_blue = bool(settings.faint_blue_as_blue)
            settings.show_separators = bool(settings.show_separators)
            settings.split_by_separator = bool(settings.split_by_separator)
            try:
                check_separator(settings.separator_barcode, settings.split_by_separator)
            except (ValueError, TypeError):
                settings.separator_barcode, settings.split_by_separator = '', False
            settings.auto_watch = bool(settings.auto_watch)
            settings.auto_save_scans = bool(settings.auto_save_scans)
            settings.validate_scan_paths()
            try:
                check_categories(settings.categories)
            except ValueError:
                settings.categories = cls().categories
            if not isinstance(settings.input_categories, dict):
                settings.input_categories = {}
            settings.input_categories = {folder: name for folder, name in settings.input_categories.items()
                                         if folder in settings.input_dirs and name in settings.categories}
            try:
                settings.examples_dir = str(local_path(settings.examples_dir)) if settings.examples_dir else ''
            except (OSError, ValueError, TypeError):
                settings.examples_dir = ''
            for name in ('stamp_threshold', 'scan_stamp_threshold'):
                value = getattr(settings, name)
                if type(value) is not int or not 50 <= value <= 99:
                    setattr(settings, name, cls.__dataclass_fields__[name].default)
            return settings
        except (OSError, ValueError, TypeError):
            return cls()

    def save(self):
        if self.duplicate_cover not in DUPLICATE_ACTIONS:
            raise ValueError('Aynı barkodlu ikinci kapak için geçersiz ayar.')
        check_separator(self.separator_barcode, self.split_by_separator)
        check_categories(self.categories)
        for name in ('stamp_threshold', 'scan_stamp_threshold'):
            value = getattr(self, name)
            if type(value) is not int or not 50 <= value <= 99:
                raise ValueError('Mühür eşleşme eşikleri 50–99 arasında tam sayı olmalıdır.')
        if self.examples_dir:
            local_path(self.examples_dir)
        self.validate_scan_paths()
        folder = ROOT / '.arar'
        folder.mkdir(exist_ok=True)
        target = folder / 'settings.json'
        temp = folder / 'settings.tmp'
        temp.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding='utf-8')
        temp.replace(target)

    @property
    def split_text(self):
        """The separator text documents are split at, or '' when covers start documents."""
        return self.separator_barcode if self.split_by_separator else ''

    def validate_scan_paths(self):
        if not isinstance(self.archive_dir,str) or not self.archive_dir.strip():
            raise ValueError('Ana arşiv klasörü seçin.')
        archive=local_path(self.archive_dir)
        if not isinstance(self.input_dirs,list) or any(not isinstance(value,str) or not value.strip() for value in self.input_dirs):
            raise ValueError('Giriş klasörleri geçerli bir klasör listesi olmalıdır.')
        inputs=[]
        for value in self.input_dirs:
            folder=local_path(value)
            if folder.exists() and not folder.is_dir():
                raise ValueError('Giriş konumu bir klasör olmalıdır.')
            if archive==folder or archive.is_relative_to(folder) or folder.is_relative_to(archive):
                raise ValueError('Giriş ve arşiv klasörleri ayrı konumlarda olmalıdır.')
            if folder in inputs:
                raise ValueError('Aynı giriş klasörü birden fazla kez eklenemez.')
            inputs.append(folder)
        if self.auto_watch and not inputs:
            raise ValueError('Otomatik izleme için en az bir giriş klasörü seçin.')
        if archive.exists() and not archive.is_dir():
            raise ValueError('Ana arşiv konumu bir klasör olmalıdır.')


@dataclass
class Evidence:
    kind: str
    box: tuple[float, float, float, float]
    confidence: float
    detail: str = ''


@dataclass
class PageResult:
    source: str
    index: int
    barcode: str = ''
    target_found: bool = False
    stamp: str = 'none'
    state: str = 'pending'  # pending, cover, cover_continued, attachment, review, separator, cancelled
    reason: str = 'Henüz incelenmedi.'
    evidence: list[Evidence] = field(default_factory=list)
    decision: str = ''  # cover, cover_continued, attachment, separator, cancelled, or empty (automatic)
    manual_barcode: str = ''
    other_barcodes: list[str] = field(default_factory=list)
    source_signature: tuple[int,int] | None = None
    first_page_error: bool = False
    duplicate_cover: bool = False  # a second cover of an earlier page's Receiving Report
    # The separator text when this page was analyzed for splitting at separators.
    # Kept with the page, so a waiting scan is grouped the way it was analyzed
    # even if the setting changes before it is saved.
    split: str = ''

    @property
    def number(self):
        return self.manual_barcode.strip() or self.barcode

    @property
    def effective_state(self):
        return self.decision or self.state

    def apply_analysis(self, result):
        """Apply a worker result on the UI thread, retaining manual choices."""
        if (self.source,self.index)!=(result.source,result.index):
            raise ValueError('Analiz sonucu farklı bir sayfaya ait.')
        for name in ('barcode','target_found','stamp','state','reason','evidence',
                     'other_barcodes','source_signature','first_page_error','duplicate_cover','split'):
            setattr(self,name,getattr(result,name))


@dataclass
class DocumentGroup:
    number: str
    pages: list[PageResult] = field(default_factory=list)


def apply_stamp_rule(page, review_mixed=True, review_plain=True):
    """Decide a Receiving Report page that has non-blue stamps; True if it needs review.

    review_mixed / review_plain: whether blue together with black/faint stamps,
    or black/faint stamps alone, need a user decision. Otherwise the page
    becomes a following page. This holds wherever the page is in its PDF.
    """
    if not page.target_found or not page.number or page.stamp not in ('mixed','black','faint'):
        return False
    mixed=page.stamp=='mixed'
    description='Mavi ve renksiz mühür birlikte bulundu.' if mixed else 'Yalnızca renksiz mühür bulundu.'
    if review_mixed if mixed else review_plain:
        page.state,page.reason='review',description+' Kapak olup olmadığını sağdaki panelden belirleyin.'
        return not page.decision
    page.state,page.reason='attachment',description+' Ayar gereği devam sayfası yapıldı.'
    return False


def previous_page(pages, i):
    """The page before pages[i] in the same PDF, passing over separators and cancelled pages."""
    for before in reversed(pages[:i]):
        if before.source!=pages[i].source:
            return None
        if before.effective_state not in SKIPPED_STATES:
            return before
    return None


def apply_cover_continuation_rule(pages, i):
    """Rule 6: a cover that does not fit on one page continues on the next one.

    A page right after a cover (or after that cover's earlier further pages)
    with the same Receiving Report barcode and no blue stamp is part of the
    cover: it stays with it at the start of its document. True if applied.
    """
    page=pages[i]
    if page.state in ('pending','separator') or not page.target_found or not page.barcode:
        return False
    if page.stamp not in ('none','black','faint') or page.first_page_error:
        return False
    before=previous_page(pages,i)
    if before is None or before.effective_state not in COVER_STATES or before.number!=page.number:
        return False
    page.state,page.reason='cover_continued',(
        f'Receiving Report {page.number} kapağının devamı: kapağın hemen arkasında aynı barkodla ve mavi mühür '
        'olmadan geldi. Kapakla birlikte belgenin başında yer alır; yeni belge başlatmaz.')
    return True


def apply_duplicate_rule(pages, i, action='ask'):
    """Rule 7: one cover per Receiving Report number; True if pages[i] needs a user decision.

    A page that would be a cover (blue stamp) although an earlier page in the
    list is already the cover of the same number is a cancelled page. action
    'remove' leaves it out of every document (never saved), 'keep' keeps it as
    a following page, 'ask' leaves the choice to the user.
    """
    page=pages[i]
    page.duplicate_cover=False
    if page.state!='cover' or not page.number:
        return False
    first=next((n for n,p in enumerate(pages[:i]) if p.effective_state=='cover' and p.number==page.number),None)
    if first is None:
        return False
    page.duplicate_cover=True
    text=(f'Receiving Report {page.number} numaralı kapak zaten var (ID {first+1}). Aynı barkod ve mavi '
          'mühürle ikinci kez geldiği için iptal sayfası sayıldı; aynı barkoda sahip yalnızca bir kapak olabilir.')
    if action=='remove':
        page.state,page.reason='cancelled',text+' Ayar gereği kaldırıldı; belgelere eklenmez ve kaydedilmez.'
    elif action=='keep':
        page.state,page.reason='attachment',text+' Ayar gereği tutuldu; devam sayfası olarak belgede kalır.'
    else:
        page.state,page.reason='review',(text+' Kaldırılsın mı (kaydedilmez), yoksa devam sayfası olarak '
                                         'belgede tutulsun mu? Sağdaki panelden karar verin.')
        return not page.decision
    return False


def opens_pdf(pages, i):
    """Whether pages[i] is the first page of its PDF, not counting separator sheets.

    Only separators directly in front of it, back to page 1, are skipped.
    """
    page=pages[i]
    while page.index:
        before=pages[i-1] if i else None
        if (before is None or before.source!=page.source or before.index!=page.index-1
                or before.effective_state!='separator'):
            return False
        i,page=i-1,before
    return True


def _separator_groups(pages):
    """Every page between two separators is one document, in scan order and across PDFs.

    A document is named after a page the user marked as cover, else after its
    first Receiving Report number, else by its place (Belge_001).
    """
    runs, unassigned = [[]], []
    for page in pages:
        state = page.effective_state
        if state == 'separator':
            runs.append([])
        elif state in ('review', 'pending'):
            unassigned.append(page)  # it may be a separator that could not be read
        elif state != 'cancelled':
            runs[-1].append(page)
    groups = []
    for run in filter(None, runs):
        number = next((p.number for p in run if p.decision == 'cover' and p.number), '') or next(
            (p.number for p in run if p.number), '')
        groups.append(DocumentGroup(number or f'Belge_{len(groups)+1:03d}', run))
    return groups, unassigned


def build_groups(pages, grouping='shared'):
    """Never merge sources implicitly and never silently drop a page.

    sequential: each cover starts a new document. shared: the following pages
    after adjacent covers are added to each of those covers' documents.
    A cover's further pages (cover_continued) stay with the cover right in
    front of them and count as part of it, also for adjacency.
    Separator sheets and cancelled pages belong to no document and are passed
    over as if they were not there; they are never saved.
    Pages analyzed for splitting at separators are grouped by those instead.
    """
    if any(page.split for page in pages):
        return _separator_groups(pages)
    groups, unassigned = [], []
    source = None
    active = []
    adjacent = False
    blocked = False
    cover = None  # the group whose cover (with its further pages) came right before
    for page in pages:
        if page.source != source:
            source, active, adjacent, blocked, cover = page.source, [], False, False, None
        state = page.effective_state
        if state in SKIPPED_STATES:
            continue
        # The user may also mark a cover's further page whose barcode was not read.
        if (state == 'cover_continued' and cover is not None
                and (page.decision == 'cover_continued' or cover.number == page.number)):
            cover.pages.append(page)
            continue
        cover = None
        if (state in ('review', 'pending', 'cover_continued')
                or (state == 'cover' and not page.number)):
            # A possible document boundary makes following assignments unsafe.
            unassigned.append(page)
            active, adjacent, blocked = [], False, True
        elif state == 'cover':
            group = DocumentGroup(page.number, [page])
            groups.append(group)
            if grouping == 'shared' and adjacent and not blocked:
                active.append(group)
            else:
                active = [group]
            adjacent, blocked, cover = True, False, group
        elif state == 'attachment':
            if active and not blocked:
                for group in active:
                    group.pages.append(page)
                adjacent = False
            else:
                unassigned.append(page)
    return groups, unassigned
