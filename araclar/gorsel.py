"""app.css sonundaki resim bölümünü yazar: apartman resmi, üç boyutlu emojiler, boş sayfa çizimleri.
Telefonlar yalnız var olan ekran dosyalarını indirdiği için resimler ayrı dosya olmaz, app.css içinde durur.
Emoji kaynağı: Microsoft Fluent Emoji 3D (MIT), npm paketi @lobehub/fluent-emoji-3d
  npm pack @lobehub/fluent-emoji-3d && tar xf lobehub-*.tgz
  python3 araclar/gorsel.py package/assets apartman.png
app.js'e yeni emoji yazılınca yeniden çalıştırılır; app.js içindeki RESIMLI listesi de buradan yazılır."""
import base64, glob, io, os, re, sys
from PIL import Image
import numpy as np

KAYNAK, BINA = sys.argv[1], sys.argv[2]
KOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app', 'src', 'main', 'assets')
CIZIM = {'zil': '1f514', 'fis': '1f9fe', 'ara': '1f50e', 'alet': '1f9f0', 'ates': '1f525', 'otel': '1f6ce', 'cop': '1f5d1'}
# Kaynakta siyaha yakın siluetler; koyu zeminde kaybolmasın diye aynı ışıkla maviye boyanır.
SILUET = {'1f464'}
PIC = '[\U0001F000-\U0001FAFF\u2600-\u26FF\u2705\u23F3\u2B00-\u2BFF]'
kod = lambda e: '-'.join('%04x' % ord(c) for c in e if c != '\uFE0F')
var = {os.path.basename(f)[:-5].replace('-fe0f', ''): f for f in glob.glob(os.path.join(KAYNAK, '*.webp'))}


def boya(im):
    a = np.asarray(im).astype(float).copy()
    l = a[..., :3] @ np.array([.299, .587, .114])
    dip, tepe = np.percentile(l[a[..., 3] > 40], [2, 98])
    t = np.clip((l - dip) / (tepe - dip), 0, 1)[..., None]
    a[..., :3] = (1 - t) * np.array([44, 96, 170]) + t * np.array([176, 214, 252])
    return Image.fromarray(a.astype('uint8'), 'RGBA')


def veri(yol, n, q, siluet=False):
    i = Image.open(yol).convert('RGBA')
    i = boya(i) if siluet else i
    k = i.getbbox(); i = i.crop(k) if k else i
    s = max(i.size); z = Image.new('RGBA', (s, s)); z.paste(i, ((s - i.width) // 2, (s - i.height) // 2))
    b = io.BytesIO(); z.resize((n, n), Image.LANCZOS).save(b, 'WEBP', quality=q, alpha_quality=80, method=6)
    return 'url(data:image/webp;base64,%s)' % base64.b64encode(b.getvalue()).decode()


js_yol = os.path.join(KOK, 'app.js'); js = open(js_yol, encoding='utf8').read()
# telefon bildirimlerinin metni (BILDIRIM_EMOJI) yazı olarak kalır; ekranda geçenler resme çevrilir
emojiler = sorted({kod(e) for e in re.findall(PIC, js)} & set(var))
js = re.sub(r"var RESIMLI = '[^']*'", "var RESIMLI = '%s'" % ' '.join(emojiler), js)
open(js_yol, 'w', encoding='utf8').write(js)

BAS = '/* ---------- Resimler: araclar/gorsel.py yazar, elle değiştirilmez ---------- */'
css_yol = os.path.join(KOK, 'app.css'); css = open(css_yol, encoding='utf8').read().split(BAS)[0].rstrip() + '\n\n' + BAS + '\n'
css += '.logo, .bina-resim { background-image: %s; }\n' % veri(BINA, 320, 82)
css += ''.join('.e-%s { background-image: %s; }\n' % (k, veri(var[k], 60, 78, k in SILUET)) for k in emojiler)
css += ''.join('.r-%s { background-image: %s; }\n' % (a, veri(var[k], 192, 80)) for a, k in CIZIM.items())
open(css_yol, 'w', encoding='utf8').write(css)
print(len(emojiler), 'emoji', len(CIZIM), 'çizim', 'app.css', len(css.encode()) // 1024, 'KB')
