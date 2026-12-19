import json, os, random, subprocess, sys
from decimal import Decimal, ROUND_HALF_UP
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor, black, white
from PIL import Image, ImageFilter
import numpy as np

OUT = sys.argv[1]
PDF = os.path.join(OUT, 'pdf'); os.makedirs(PDF, exist_ok=True)
W, H = letter
Q = lambda x: Decimal(str(x)).quantize(Decimal('0.01'), ROUND_HALF_UP)
BUYER = ['Cedar Ridge Builders LLC', '2150 Brushy Creek Rd, Suite 4', 'Austin, TX 78717', 'ap@cedarridge-builders.example']

VENDORS = {
 'lol': dict(name='Live Oak Lumber Co.', addr=['4410 Mill Road', 'Round Rock, TX 78664', 'billing@liveoak-lumber.example', '(512) 555-0141'],
            font='Helvetica', accent='#5B3A1E', header='left', grid=False, stripe='#F3ECE4', totals_box=True),
 'bpw': dict(name='Brazos Plumbing Wholesale', addr=['77 Industrial Blvd', 'Waco, TX 76705', 'ar@brazos-plumbing.example', '(254) 555-0177'],
            font='Times-Roman', accent='#1F4E79', header='right', grid=True, stripe=None, totals_box=False),
 'hce': dict(name='Hill Country Electric Supply', addr=['912 Ranch Road 12', 'San Marcos, TX 78666', 'invoices@hcelectric.example', '(512) 555-0188'],
            font='Helvetica', accent='#B8860B', header='banner', grid=False, stripe='#FBF6E6', totals_box=True),
 'ler': dict(name='Longhorn Equipment Rental', addr=['3300 FM 1626', 'Manchaca, TX 78652', 'rentals@longhorn-rent.example', '(512) 555-0123'],
            font='Courier', accent='#8B0000', header='left', grid=True, stripe=None, totals_box=False),
 'chd': dict(name='Caliche Haul & Disposal', addr=['18 Quarry Lane', 'Buda, TX 78610', 'office@calichehaul.example', '(512) 555-0156'],
            font='Helvetica', accent='#2E5E3E', header='right', grid=False, stripe='#EAF2EC', totals_box=False),
 'mos': dict(name='Mesquite Office Supply', addr=['601 Congress Ave, Unit 210', 'Austin, TX 78701', 'orders@mesquite-office.example', '(512) 555-0110'],
            font='Times-Roman', accent='#4B2E83', header='banner', grid=True, stripe=None, totals_box=True),
 'pss': dict(name='Pecan Street Scaffolding', addr=['505 E 6th St, Bay 3', 'Austin, TX 78701', 'billing@pecanscaffold.example', '(512) 555-0199'],
            font='Helvetica', accent='#444444', header='left', grid=True, stripe=None, totals_box=True),
}
BOLD = {'Helvetica': 'Helvetica-Bold', 'Times-Roman': 'Times-Bold', 'Courier': 'Courier-Bold'}

def build(v, number, date, due, items, tax_rate, discount=0, terms='Net 30', po=None):
    lines = [{'description': d, 'quantity': q, 'unit_price': Q(p), 'amount': Q(Q(p) * q)} for d, q, p in items]
    sub = sum((l['amount'] for l in lines), Decimal('0'))
    disc = Q(discount)
    tax = Q((sub - disc) * Decimal(str(tax_rate)) / 100)
    return dict(vendor=v, number=number, date=date, due=due, lines=lines, subtotal=sub, discount=disc, tax_rate=tax_rate,
                tax=tax, total=sub - disc + tax, terms=terms, po=po,
                printed_subtotal=None, printed_total=None, title='INVOICE', note=None)

def draw(c, inv, lines_per_page=24):
    v = VENDORS[inv['vendor']]; f, fb = v['font'], BOLD[v['font']]; acc = HexColor(v['accent'])
    pages = [inv['lines'][i:i + lines_per_page] for i in range(0, len(inv['lines']), lines_per_page)] or [[]]
    for pi, chunk in enumerate(pages):
        y = H - 54
        if v['header'] == 'banner':
            c.setFillColor(acc); c.rect(0, H - 92, W, 92, fill=1, stroke=0); c.setFillColor(white)
            c.setFont(fb, 20); c.drawString(48, H - 50, v['name'])
            c.setFont(f, 8.5); c.drawString(48, H - 66, '  ·  '.join(v['addr'][:2])); c.drawString(48, H - 78, '  ·  '.join(v['addr'][2:]))
            c.setFont(fb, 24); c.drawRightString(W - 48, H - 56, inv['title'])
            c.setFillColor(black); y = H - 120
            meta_x, meta_align = W - 48, 'r'
        elif v['header'] == 'right':
            c.setFillColor(acc); c.setFont(fb, 26); c.drawString(48, y, inv['title']); c.setFillColor(black)
            c.setFont(fb, 14); c.drawRightString(W - 48, y, v['name'])
            c.setFont(f, 8.5)
            for i, a in enumerate(v['addr']): c.drawRightString(W - 48, y - 14 - i * 10.5, a)
            y -= 70; meta_x, meta_align = 48, 'l'
        else:
            c.setFillColor(acc); c.setFont(fb, 18); c.drawString(48, y, v['name']); c.setFillColor(black)
            c.setFont(f, 8.5)
            for i, a in enumerate(v['addr']): c.drawString(48, y - 15 - i * 10.5, a)
            c.setFont(fb, 22); c.drawRightString(W - 48, y, inv['title'])
            y -= 66; meta_x, meta_align = W - 48, 'r'
        meta = []
        if inv['number'] is not None:
            meta.append(('Invoice #' if inv['title'] == 'INVOICE' else 'Order #', inv['number']))
        meta.append(('Date', inv['date']))
        if inv['due']: meta.append(('Due Date', inv['due']))
        if inv['po']: meta.append(('PO', inv['po']))
        meta.append(('Terms', inv['terms'])) if inv['terms'] else None
        meta.append(('Page', f'{pi + 1} of {len(pages)}'))
        c.setFont(f, 9.5)
        my = y + (40 if meta_align == 'r' and v['header'] != 'banner' else 0)
        for i, (k, val) in enumerate(meta):
            txt = f'{k}: {val}'
            (c.drawRightString if meta_align == 'r' else c.drawString)(meta_x, my - i * 12.5, txt)
        bx = W - 250 if meta_align == 'l' else 48
        c.setFont(fb, 9.5); c.drawString(bx, y, 'BILL TO'); c.setFont(f, 9.5)
        for i, b in enumerate(BUYER): c.drawString(bx, y - 13 - i * 11.5, b)
        y -= 90
        cols = [(48, 'Description', 'l'), (370, 'Qty', 'r'), (465, 'Unit Price', 'r'), (W - 48, 'Amount', 'r')]
        c.setFillColor(acc); c.rect(44, y - 5, W - 88, 17, fill=1, stroke=0); c.setFillColor(white); c.setFont(fb, 9)
        for x, t, a in cols: (c.drawString if a == 'l' else c.drawRightString)(x + (4 if a == 'l' else -4), y, t)
        c.setFillColor(black); c.setFont(f, 9); y -= 18
        for ri, l in enumerate(chunk):
            if v['stripe'] and ri % 2 == 1:
                c.setFillColor(HexColor(v['stripe'])); c.rect(44, y - 4, W - 88, 15, fill=1, stroke=0); c.setFillColor(black)
            c.drawString(52, y, l['description']); c.drawRightString(366, y, str(l['quantity']))
            c.drawRightString(461, y, f"{l['unit_price']:,.2f}"); c.drawRightString(W - 52, y, f"{l['amount']:,.2f}")
            if v['grid']: c.setStrokeColor(HexColor('#BBBBBB')); c.line(44, y - 4, W - 44, y - 4); c.setStrokeColor(black)
            y -= 15
        if pi == len(pages) - 1 and inv['title'] == 'INVOICE':
            y -= 10
            rows = [('Subtotal', inv['printed_subtotal'] if inv['printed_subtotal'] is not None else inv['subtotal'])]
            if inv['discount']: rows.append(('Discount', -inv['discount']))
            rows.append((f"Sales Tax ({inv['tax_rate']}%)" if inv['tax_rate'] else 'Sales Tax', inv['tax']))
            rows.append(('TOTAL DUE (USD)', inv['printed_total'] if inv['printed_total'] is not None else inv['total']))
            if v['totals_box']:
                c.setStrokeColor(acc); c.rect(330, y - len(rows) * 16 + 4, W - 374, len(rows) * 16 + 6, fill=0, stroke=1); c.setStrokeColor(black)
            for k, val in rows:
                big = k.startswith('TOTAL'); c.setFont(fb if big else f, 10.5 if big else 9.5)
                s = f"-${-val:,.2f}" if val < 0 else f"${val:,.2f}"
                c.drawRightString(470, y - 6, k); c.drawRightString(W - 52, y - 6, s); y -= 16
        elif pi < len(pages) - 1:
            c.setFont(f, 8.5); c.drawRightString(W - 48, 84, 'Continued on next page')
        foot = inv['note'] or f"Thank you for your business. Please reference the invoice number with your payment. Remit to {v['addr'][2]}."
        size = 8
        while c.stringWidth(foot, f, size) > W - 96 and size > 5.5: size -= 0.25
        c.setFont(f, size); c.drawString(48, 52, foot)
        c.showPage()

def to_pdf(inv, path):
    c = canvas.Canvas(path, pagesize=letter, pageCompression=1)
    c.setTitle(f"{VENDORS[inv['vendor']]['name']} {inv['number'] or ''}".strip()); c.setAuthor(VENDORS[inv['vendor']]['name'])
    draw(c, inv); c.save()

def to_scan(inv, path, skew, noise, dpi):
    tmp = path + '.src.pdf'; to_pdf(inv, tmp)
    subprocess.run(['pdftoppm', '-r', str(dpi), '-gray', '-png', '-singlefile', tmp, path + '.img'], check=True)
    img = Image.open(path + '.img.png').convert('L')
    if skew: img = img.rotate(skew, resample=Image.BICUBIC, expand=True, fillcolor=232)
    a = np.asarray(img).astype(np.int16)
    a = a + np.random.default_rng(len(path)).normal(0, noise, a.shape).astype(np.int16)
    a = np.clip(a * 0.93 + 12, 0, 255).astype(np.uint8)
    img = Image.fromarray(a)
    if noise: img = img.filter(ImageFilter.GaussianBlur(0.5))
    img.save(path, 'PDF', resolution=dpi, quality=60)
    os.remove(tmp); os.remove(path + '.img.png')

random.seed(2026)
E = []  # emails
def add(no, case, subject, files, status, button=None, result=None, note=None):
    E.append(dict(no=no, case=case, subject=subject, files=files, expected_status=status, slack_button=button, expected_result=result, note=note))

def fname(no, vendor, number, suffix=''):
    return f"e{no:02d}-{vendor}-{(number or 'no-number').lower()}{suffix}.pdf"

INV = {}
def mk(no, inv, suffix='', scan=None):
    fn = fname(no, inv['vendor'], inv['number'], suffix)
    p = os.path.join(PDF, fn)
    if scan: to_scan(inv, p, **scan)
    else: to_pdf(inv, p)
    INV[fn] = inv
    return fn

lumber = [('2x4x8 SPF stud, kiln dried', 160, 4.85), ('2x6x12 #2 SYP', 48, 11.40), ('1/2 in. CDX plywood 4x8', 40, 38.20),
          ('7/16 in. OSB sheathing 4x8', 60, 17.95), ('3 in. framing nails, 50 lb box', 3, 89.00), ('Delivery, flatbed', 1, 75.00)]
# 1 clean
i1 = build('lol', 'LOL-24817', '2026-11-30', '2026-12-30', lumber, 8.25)
f1 = mk(1, i1); add(1, 'Clean invoice', 'Invoice LOL-24817 from Live Oak Lumber Co.', [f1], 'in_quickbooks', result='Bill + PDF')
# 2 clean
i2 = build('bpw', 'BPW-2304', '2026-12-01', '2026-12-31', [('PEX tubing 1/2 in. x 100 ft', 6, 46.00), ('Ball valve 3/4 in.', 14, 12.50),
           ('P-trap 1-1/2 in.', 10, 7.95), ('ABS cement, 16 oz', 8, 9.40)], 8.25)
f2 = mk(2, i2); add(2, 'Clean invoice', 'BPW-2304 invoice', [f2], 'in_quickbooks', result='Bill + PDF')
# 3 clean
i3 = build('hce', 'HCE-0091', '2026-12-02', '2027-01-01', [('12/2 NM-B Romex, 250 ft', 6, 112.40), ('Single-pole switch, 15A', 50, 1.89),
           ('Duplex receptacle, 20A', 60, 2.35), ('Load center 200A, 40 space', 1, 289.00), ('Circuit breaker 20A single pole', 18, 9.60)], 8.25)
f3 = mk(3, i3); add(3, 'Clean invoice', 'Invoice HCE-0091', [f3], 'in_quickbooks', result='Bill + PDF')
# 4 clean
i4 = build('ler', 'R-5521', '2026-12-03', '2027-01-02', [('Mini excavator 3.5T, weekly rate', 1, 1150.00), ('Delivery and pickup', 1, 180.00),
           ('Damage waiver 12%', 1, 138.00), ('Fuel surcharge', 1, 42.50)], 8.25, terms='Net 30')
f4 = mk(4, i4); add(4, 'Clean invoice', 'Rental invoice R-5521', [f4], 'in_quickbooks', result='Bill + PDF')
# 5 clean (no tax on disposal service)
i5 = build('chd', '40217', '2026-12-04', '2026-12-19', [('30 yd roll-off dumpster, 7-day', 1, 495.00), ('Overweight charge, per ton', 2, 65.00),
           ('Fuel and environmental fee', 1, 38.00)], 0, terms='Net 15')
f5 = mk(5, i5); add(5, 'Clean invoice', 'Caliche Haul invoice 40217', [f5], 'in_quickbooks', result='Bill + PDF')
# 6 clean
i6 = build('mos', 'MOS-26-1187', '2026-12-05', '2027-01-04', [('Copy paper, letter, 10-ream case', 3, 54.99), ('Plan tubes 37 in., pack of 6', 2, 23.50),
           ('Toner cartridge, black, high yield', 2, 118.00), ('Site clipboard, aluminum', 5, 14.25)], 8.25)
f6 = mk(6, i6); add(6, 'Clean invoice', 'Mesquite Office Supply - invoice MOS-26-1187', [f6], 'in_quickbooks', result='Bill + PDF')
# 7 clean second LOL
i7 = build('lol', 'LOL-24903', '2026-12-08', '2027-01-07', [('2x10x16 #2 SYP', 24, 26.80), ('Joist hanger 2x10, galvanized', 48, 2.15),
           ('5/8 in. Type X drywall 4x12', 35, 19.60), ('Delivery, flatbed', 1, 75.00)], 8.25)
f7 = mk(7, i7); add(7, 'Clean invoice, second from vendor', 'Live Oak Lumber invoice LOL-24903', [f7], 'in_quickbooks', result='Bill + PDF')
# 8 clean with discount
i8 = build('hce', 'HCE-0104', '2026-12-09', '2027-01-08', [('LED wafer light 6 in., 4-pack', 12, 39.90), ('Wire nuts, assorted, jar', 4, 11.25),
           ('EMT conduit 3/4 in. x 10 ft', 40, 8.70), ('GFCI receptacle 20A', 16, 21.40)], 8.25, discount=75.00)
f8 = mk(8, i8); add(8, 'Clean invoice with discount', 'Invoice HCE-0104 (contractor discount applied)', [f8], 'in_quickbooks', result='Bill + PDF')
# 9 multipage 48 lines
cat = ['PVC pipe 3/4 in. x 10 ft', 'Copper elbow 1/2 in.', 'Ball valve 3/4 in.', 'PEX tubing 1/2 in. x 100 ft', 'Pipe hanger, galvanized',
       'Teflon tape, 1/2 in.', 'Shutoff valve, quarter turn', 'P-trap 1-1/2 in.', 'ABS cement, 16 oz', 'Flex supply line 20 in.']
items9 = [(f"{cat[k % 10]} (bin {k + 1:02d})", random.randint(1, 30), random.choice([2.15, 3.40, 7.95, 12.50, 18.75, 46.00, 64.30])) for k in range(48)]
i9 = build('bpw', 'BPW-2311', '2026-12-10', '2027-01-09', items9, 8.25, discount=150.00)
f9 = mk(9, i9); add(9, 'Multi-page, 48 lines', 'BPW-2311 - December job pack', [f9], 'in_quickbooks', result='Bill + PDF')
# 10 two PDFs
i10a = build('ler', 'R-5604', '2026-12-11', '2027-01-10', [('Skid steer loader, daily rate', 3, 285.00), ('Bucket attachment', 3, 35.00),
            ('Delivery and pickup', 1, 150.00)], 8.25)
i10b = build('chd', '40288', '2026-12-11', '2026-12-26', [('20 yd roll-off dumpster, 7-day', 1, 395.00), ('Extra swap', 1, 175.00)], 0, terms='Net 15')
f10a = mk(10, i10a, '-a'); f10b = mk(10, i10b, '-b')
add(10, 'Two invoices in one email', 'Two invoices: R-5604 and 40288', [f10a, f10b], 'in_quickbooks x2', result='2 Bill + PDF')
# 11 dup level 2 of #1
i11 = dict(i1); f11 = mk(11, i11, '-resent'); add(11, 'Duplicate, level 2 (same as #1)', 'Fwd: Invoice LOL-24817 from Live Oak Lumber Co.', [f11], 'rejected_duplicate', result='no Bill', note='send after #1')
# 12 dup level 3 of #5
i12 = dict(i5); i12['number'] = '40231'
f12 = mk(12, i12); add(12, 'Duplicate, level 3 (amount and date as #5)', 'Caliche Haul invoice 40231', [f12], 'slack', 'Reject', 'no Bill', note='send after #5')
# 13 lines sum != subtotal
i13 = build('mos', 'MOS-26-1215', '2026-12-12', '2027-01-11', [('Copy paper, letter, 10-ream case', 2, 54.99), ('Dry-erase markers, 12-pack', 3, 13.80),
            ('Field notebook, waterproof', 10, 8.95)], 8.25)
i13['printed_subtotal'] = i13['subtotal'] + Decimal('100.00')
i13['tax'] = Q(i13['printed_subtotal'] * Decimal('8.25') / 100); i13['total'] = i13['printed_subtotal'] + i13['tax']
f13 = mk(13, i13); add(13, 'Line sum ≠ subtotal', 'Invoice MOS-26-1215', [f13], 'slack', 'Reject', 'no Bill')
# 14 subtotal + tax - discount != total
i14 = build('hce', 'HCE-0117', '2026-12-14', '2027-01-13', [('Romex 14/2 NM-B, 250 ft', 4, 89.90), ('Old-work box, 1-gang', 40, 1.35),
            ('Dimmer switch, LED compatible', 8, 24.60)], 8.25, discount=25.00)
i14['printed_total'] = i14['total'] + Decimal('50.00')
f14 = mk(14, i14); add(14, 'Subtotal + tax − discount ≠ total', 'HCE-0117 invoice', [f14], 'slack', 'Reject', 'no Bill')
# 15 no invoice number
i15 = build('ler', None, '2026-12-15', '2027-01-14', [('Scissor lift 19 ft, weekly rate', 1, 395.00), ('Delivery and pickup', 1, 150.00)], 8.25)
f15 = mk(15, i15); add(15, 'No invoice number', 'Longhorn Equipment Rental - invoice', [f15], 'rejected_missing_field', result='no Bill')
# 16 scan straight
i16 = build('lol', 'LOL-24966', '2026-12-15', '2027-01-14', [('Pressure-treated 4x4x8', 30, 12.65), ('Deck screws 3 in., 5 lb', 6, 34.90),
            ('Concrete mix 80 lb', 40, 6.45)], 8.25)
f16 = mk(16, i16, '-scan', scan=dict(skew=0, noise=4, dpi=150)); add(16, 'Scan, straight', 'Scanned invoice LOL-24966', [f16], 'slack', 'Post to QuickBooks', 'Bill + PDF')
# 17 scan skewed noisy
i17 = build('bpw', 'BPW-2329', '2026-12-16', '2027-01-15', [('Water heater 50 gal, gas', 1, 689.00), ('Gas flex connector 24 in.', 2, 18.40),
            ('Expansion tank 2 gal', 1, 42.75), ('Copper pipe 3/4 in. x 10 ft', 6, 38.20)], 8.25)
f17 = mk(17, i17, '-scan', scan=dict(skew=1.6, noise=10, dpi=120)); add(17, 'Scan, tilted and noisy', 'Brazos invoice (scan) BPW-2329', [f17], 'slack', 'Post to QuickBooks', 'Bill + PDF')
# 18 not invoice: order confirmation
i18 = build('lol', 'SO-77310', '2026-12-16', None, [('2x4x8 SPF stud, kiln dried', 200, 4.85), ('1/2 in. CDX plywood 4x8', 50, 38.20)], 0, terms=None)
i18['title'] = 'ORDER CONFIRMATION'
i18['note'] = 'This is an order confirmation, not an invoice. An invoice will be issued on delivery. Estimated delivery: 2026-12-22.'
f18 = mk(18, i18); add(18, 'Not an invoice: order confirmation', 'Order confirmation SO-77310', [f18], 'skipped_not_invoice', result='no Bill')
# 19 no attachment
add(19, 'Email without attachment', 'Question about our account', [], 'skipped_no_attachment', result='no Bill')
# 20 new vendor
i20 = build('pss', 'PSS-0042', '2026-12-17', '2027-01-16', [('Frame scaffold 5x6.4, weekly rental', 12, 18.00), ('Guardrail set', 6, 9.50),
            ('Erect and dismantle, crew of 2', 1, 640.00)], 8.25)
f20 = mk(20, i20); add(20, 'New vendor', 'Invoice PSS-0042 - Pecan Street Scaffolding', [f20], 'slack', 'Post to QuickBooks', 'Vendor + Bill + PDF')

def expv(fn):
    inv = INV[fn]; v = VENDORS[inv['vendor']]
    is_inv = inv['title'] == 'INVOICE'
    return dict(file=fn, is_invoice=is_inv, vendor_name=v['name'], invoice_number=inv['number'] if is_inv else None,
                invoice_date=inv['date'], due_date=inv['due'], currency='USD', line_count=len(inv['lines']),
                lines_sum=str(sum(l['amount'] for l in inv['lines'])),
                subtotal=str(inv['printed_subtotal'] if inv['printed_subtotal'] is not None else inv['subtotal']),
                discount=str(inv['discount']), tax=str(inv['tax']),
                total=str(inv['printed_total'] if inv['printed_total'] is not None else inv['total']))
for e in E:
    e['documents'] = [expv(f) for f in e['files']]
json.dump(dict(company='Cedar Ridge Builders LLC', generated='2026-12-19', emails=E), open(os.path.join(OUT, 'expectations.json'), 'w'), ensure_ascii=False, indent=2)
for e in E:
    print(e['no'], e['expected_status'], [ (d['file'], d['subtotal'], d['tax'], d['total']) for d in e['documents']])
