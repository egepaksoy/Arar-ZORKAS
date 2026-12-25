# Arar — Geliştiren: ZORKAS A.Ş.
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from local_dependencies import activate_local_dependencies
activate_local_dependencies()
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from arar.barcodes import CODE39_RAW, WIDTHS, barcode_regions, decode_blurred_code39, decode_region
from arar.detection import analyze_page, find_report_barcodes, list_pages
from arar.report_ocr import heading_distance, strip_heading
from arar.stamps import Stamp



def barcode_image(value, checksum_error=0):
    symbols=[104]+[ord(c)-32 for c in value]
    symbols += [((symbols[0]+sum(i*v for i,v in enumerate(symbols[1:],1)))+checksum_error)%103,106]
    row=[False]*30
    black=True
    for width in [int(c) for symbol in symbols for c in WIDTHS[symbol]]:
        row.extend([black]*width*3)
        black=not black
    row.extend([False]*30)
    return Image.fromarray(np.where(np.tile(row,(70,1)),0,255).astype('uint8'))


def report_image(value='NEW1234567', with_barcode=True, checksum_error=0):
    image=Image.new('RGB',(1500,1050),(236,239,242))
    draw=ImageDraw.Draw(image)
    font=ImageFont.load_default(size=32)
    text='Receiving Report No.'
    draw.text((90,160),text,font=font,fill=(40,45,80))
    box=draw.textbbox((90,160),text,font=font)
    if with_barcode:
        image.paste(barcode_image(value,checksum_error),(60,box[3]+8))
    draw.text((870,160),'PART NO',font=font,fill='black')
    image.paste(barcode_image('PRODUCT123'),(840,box[3]+8))
    return image,box


def blurred_symbol(widths,module=1.65,sigma=1.4):
    """Bars as a low-resolution scan leaves them: narrow ones merge into grey."""
    edges=(np.r_[0,np.cumsum(widths)]*module*10).astype(int)+400
    row=np.zeros((edges[-1]+400)//10*10)
    for a,b in zip(edges[:-1:2],edges[1::2]):
        row[a:b]=1
    symbol=np.tile(row.reshape(-1,10).mean(axis=1),(58,1))
    symbol=cv2.GaussianBlur(symbol,(0,0),sigmaX=sigma,sigmaY=.1)
    noise=np.random.default_rng(3).normal(0,3,symbol.shape)
    return np.clip(250-190*symbol+noise,0,255).astype(np.uint8)


def code39_widths(value,ratio=2):
    return [w for c in '*'+value+'*' for w in [ratio if e.isupper() else 1 for e in CODE39_RAW[c]]+[1]][:-1]


def code128_widths(value):
    symbols=[104]+[ord(c)-32 for c in value]
    symbols+=[(symbols[0]+sum(i*v for i,v in enumerate(symbols[1:],1)))%103,106]
    return [int(c) for symbol in symbols for c in WIDTHS[symbol]]


BLUE=[Stamp('blue',(1,1,20,20),.95)]


class HeadingTests(unittest.TestCase):
    def test_heading_text_tolerates_ocr_slips_but_not_other_labels(self):
        for text in ('RECEIVING REPORT NO','Receiving Report No.','RECEIVlNG REP0RT N0','RECEIVING REPORTNO'):
            with self.subTest(text=text):
                self.assertLessEqual(heading_distance(text),3)
        for text in ('PART NO UM113T143500100F','LAST LOGISTIC LOCATION','RECEIVING REPORT','SUPPLIER PART NO'):
            with self.subTest(text=text):
                self.assertGreater(heading_distance(text),3)

    def test_heading_strip_is_read_with_real_ocr(self):
        image,box=report_image()
        label=np.asarray(image.convert('L'))[:,40:800]
        self.assertGreater(strip_heading(label[box[1]-8:box[3]+6]),.8)
        self.assertEqual(strip_heading(label[box[3]+10:box[3]+76]),0.)   # the bars alone
        self.assertEqual(strip_heading(np.full((40,300),230,np.uint8)),0.)

    def test_heading_of_a_tilted_scan_is_read(self):
        # Bars of a tilted symbol reach into the strip above it, and at 1.5 degrees
        # the first letters touch its bottom edge as well.
        widths=np.array(code39_widths('TEST12026163'))
        symbol=np.repeat(np.arange(len(widths))%2==0,widths*5)
        image=Image.new('L',(1500,700),250)
        ImageDraw.Draw(image).text((200,250),'RECEIVING REPORT NO',font=ImageFont.load_default(size=34),fill=30)
        image.paste(Image.fromarray(np.where(np.tile(symbol,(80,1)),30,250).astype(np.uint8)),(200,289))
        for angle in (-1.5,-1,-.5,-.25,0,.25,.5,1,1.5):
            with self.subTest(angle=angle):
                page=np.asarray(image.rotate(angle,Image.Resampling.BICUBIC,fillcolor=250))
                reports,others,_,_=find_report_barcodes(page,300)
                self.assertEqual([b.value for b,_,_ in reports],['TEST12026163'])
                self.assertEqual(others,[])

    def test_bars_are_found_but_text_lines_are_not(self):
        image,_=report_image()
        draw=ImageDraw.Draw(image)
        font=ImageFont.load_default(size=28)
        for y in range(600,1000,40):
            draw.text((60,y),'Lorem ipsum dolor sit amet consectetur 1234567890',font=font,fill='black')
        regions=barcode_regions(np.asarray(image.convert('L')),288)
        self.assertEqual(len(regions),2)
        self.assertTrue(all(r.box[1]>150 and r.box[3]<320 for r in regions))


class BlurredBarcodeTests(unittest.TestCase):
    def test_merged_code39_bars_are_read_in_both_directions(self):
        symbol=blurred_symbol(code39_widths('TEST12026163'))
        box=(38,0,symbol.shape[1]-38,58)
        self.assertEqual(decode_region(symbol,box,150)[0],[])     # the ordinary reader cannot
        self.assertEqual(decode_blurred_code39(symbol,box).value,'TEST12026163')
        self.assertEqual(decode_blurred_code39(symbol[::-1,::-1],box,True).value,'TEST12026163')

    def test_other_or_too_blurred_symbols_give_no_value(self):
        for symbol in (blurred_symbol(code128_widths('TEST12026163')),
                       blurred_symbol(code39_widths('TEST12026163'),sigma=4)):
            self.assertIsNone(decode_blurred_code39(symbol,(38,0,symbol.shape[1]-38,58)))

    def test_whole_blurred_symbol_under_its_heading_is_found(self):
        symbol=blurred_symbol(code39_widths('TEST12026163'))
        image=Image.new('RGB',(1240,1754),(250,250,250))
        ImageDraw.Draw(image).text((140,170),'RECEIVING REPORT NO',font=ImageFont.load_default(size=22),fill=(40,40,40))
        image.paste(Image.fromarray(symbol),(100,200))
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/'scan.pdf'
            image.save(source,'PDF',resolution=150,quality=95)
            result=analyze_page(list_pages(source)[0])
        self.assertEqual(result.barcode,'TEST12026163')


class ReportFlowTests(unittest.TestCase):
    def analyze(self,image,stamps=(),**kwargs):
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/'scan.pdf'
            image.save(source,'PDF',resolution=288,quality=100)
            with patch('arar.detection.find_stamps',return_value=list(stamps)):
                return analyze_page(list_pages(source)[0],**kwargs)

    def test_report_barcode_is_told_apart_by_its_heading(self):
        result=self.analyze(report_image()[0],BLUE)
        self.assertEqual(result.barcode,'NEW1234567')
        self.assertTrue(result.target_found)
        self.assertIn('PRODUCT123',result.other_barcodes)
        self.assertTrue(any(e.kind=='heading' for e in result.evidence))
        self.assertEqual(result.state,'cover')

    def test_rotated_and_upside_down_pages_are_read(self):
        image,_=report_image()
        for rotation in (90,180,270):
            with self.subTest(rotation=rotation):
                result=self.analyze(image.rotate(rotation,expand=True,fillcolor=(236,239,242)))
                self.assertEqual(result.barcode,'NEW1234567')
                self.assertIn('PRODUCT123',result.other_barcodes)

    def test_unreadable_report_requires_review_even_with_blue_stamp(self):
        image,_=report_image(checksum_error=1)
        result=self.analyze(image,BLUE,review_missing_stamp=False)
        self.assertTrue(result.target_found)
        self.assertFalse(result.barcode)
        self.assertFalse(result.first_page_error)
        self.assertEqual(result.state,'review')
        self.assertIn('yazısı bulundu',result.reason)

    def test_missing_report_barcode_does_not_adopt_adjacent_product(self):
        result=self.analyze(report_image(with_barcode=False)[0],BLUE)
        self.assertFalse(result.target_found)
        self.assertFalse(result.barcode)
        self.assertEqual(result.other_barcodes,['PRODUCT123'])
        self.assertEqual(result.state,'attachment')

    def test_conflicting_codes_under_header_require_review(self):
        image,box=report_image()
        image.paste(barcode_image('SECOND1234'),(60,box[3]+90))
        result=self.analyze(image,BLUE)
        self.assertEqual(result.state,'review')
        self.assertFalse(result.barcode)
        self.assertIn('Birden fazla',result.reason)


if __name__=='__main__':
    unittest.main()
