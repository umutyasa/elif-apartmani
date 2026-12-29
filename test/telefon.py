"""Sanal telefonda (Android emülatörü) kurulum, geçiş ve dayanıklılık denemeleri. GitHub'da çalışır: .github/workflows/telefon.yml
Kullanım: telefon.py eski.apk yeni.apk   — veriler uydurmadır, ortak kayda hiç bağlanılmaz (oturum sahte)."""
import json, re, subprocess, sys, time
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from veri import apartman

PAKET = 'com.elifapartmani'
D = '/data/data/%s/' % PAKET
KALAN = []


def adb(*a, girdi=None, sure=90):
    r = subprocess.run(['adb', *a], input=girdi, capture_output=True, timeout=sure)
    return (r.stdout + r.stderr).decode('utf-8', 'replace')


def kabuk(k, **x):
    return adb('shell', k, **x)


def yaz(ad, metin):
    open('/tmp/_y', 'w', encoding='utf-8').write(metin)
    adb('push', '/tmp/_y', '/data/local/tmp/_y')
    sahip = kabuk('stat -c %u ' + D).strip()
    kabuk("mkdir -p $(dirname {0}) && cp /data/local/tmp/_y {0} && chown -R {1}:{1} {2}files {2}shared_prefs 2>/dev/null; chmod 660 {0}; restorecon -R {2}".format(D + ad, sahip, D))


def oku(ad):
    return kabuk('cat ' + D + ad + ' 2>/dev/null')


def var(ad):
    return 'evet' in kabuk('[ -e ' + D + ad + ' ] && echo evet')


def ayar(dosya, **alan):
    t = "<?xml version='1.0' encoding='utf-8' standalone='yes' ?>\n<map>\n"
    for k, v in alan.items():
        t += '<boolean name="%s" value="%s" />\n' % (k, str(v).lower()) if isinstance(v, bool) else '<long name="%s" value="%d" />\n' % (k, v) if v > 2**31 else '<int name="%s" value="%d" />\n' % (k, v)
    yaz('shared_prefs/%s.xml' % dosya, t + '</map>\n')


def kapat():
    kabuk('am force-stop ' + PAKET)


def ac(bekle=6):
    adb('logcat', '-c')
    s = kabuk('am start -W -n %s/.MainActivity' % PAKET)
    time.sleep(bekle)
    if 'ekran oluşturuldu' not in gunluk() and PAKET not in kabuk('dumpsys activity activities | grep -i resumed'):
        print('    açılmadı, yeniden deneniyor:', ' '.join(s.split())[:300], '|', ' '.join(kabuk('dumpsys activity activities | grep -i resumed').split())[:200], flush=True)
        kabuk('am start -W -n %s/.MainActivity' % PAKET)
        time.sleep(bekle)


def ekran():  # görünen yazılar
    for _ in range(4):
        kabuk('uiautomator dump /sdcard/e.xml')
        t = kabuk('cat /sdcard/e.xml')
        if '<node' in t:
            return ' | '.join(x for x in re.findall(r'(?:text|content-desc)="([^"]+)"', t))
        time.sleep(2)
    return ''


def gorene_kadar(metin, sure=40):
    son = time.time() + sure
    e = ''
    while time.time() < son:
        e = ekran()
        if metin in e:
            return e
        for d in ('Allow', 'ALLOW', 'Wait', 'Close app'):  # bildirim izni ve sistem pencereleri
            if d in e:
                dokun(d)
        time.sleep(1.5)
    raise AssertionError('ekranda yok: %r; görünen: %s' % (metin, e[:700]))


def dokun(metin):
    t = kabuk('cat /sdcard/e.xml')
    m = re.search(r'(?:text|content-desc)="%s"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"' % re.escape(metin), t)
    if m:
        a, b, c, d = map(int, m.groups())
        kabuk('input tap %d %d' % ((a + c) // 2, (b + d) // 2))


def gunluk():
    return adb('logcat', '-d', '-s', 'Elif:*', 'AndroidRuntime:E')


def deneme(ad):
    def sar(f):
        t = time.time()
        try:
            f()
            print('✓ %s (%d sn)' % (ad, time.time() - t), flush=True)
        except Exception as e:
            KALAN.append(ad)
            print('✗ %s\n    %s: %s\n    %s' % (ad, type(e).__name__, str(e)[:900], gunluk()[-1500:].replace('\n', '\n    ')), flush=True)
    return sar


V = apartman()
AD = V['daireler'][0]['kiraci'] or V['daireler'][1]['kiraci']
OTURUM = dict(email='a@x', idToken='t', refreshToken='GIZLIANAHTAR', bitis=0)
API = int(kabuk('getprop ro.build.version.sdk').strip())
print('Android API', API, '| WebView', kabuk('dumpsys webviewupdate | grep -m1 "Current WebView"').strip(), flush=True)
adb('root')
time.sleep(3)
adb('wait-for-device')
kabuk('settings put global window_animation_scale 0; settings put system screen_off_timeout 1800000; svc power stayon true; svc wifi disable; svc data disable; cmd connectivity airplane-mode enable')
time.sleep(5)
print('ağ:', 'AÇIK' if '1 received' in kabuk('ping -c1 -W3 8.8.8.8') else 'kapalı', flush=True)


def veri_var():
    try:
        j = json.loads(oku('files/data.json'))
        return len(j['daireler']), len(j['odemeler'])
    except Exception as e:
        return str(e)


BEKLENEN = (len(V['daireler']), len(V['odemeler']))


@deneme('Eski sürümün üstüne kurulunca kayıtlar duruyor, giriş anahtarı ayrı dosyaya geçiyor')
def _():
    print('   ', adb('install', '-r', sys.argv[1], sure=300).strip()[-60:])
    if API >= 33:  # izin penceresi denemenin önüne geçmesin
        kabuk('pm grant %s android.permission.POST_NOTIFICATIONS' % PAKET)
    ac(4)
    kapat()
    yaz('files/data.json', json.dumps(dict(V, _oturum=OTURUM), ensure_ascii=False))
    ac(6)
    kapat()
    s = adb('install', '-r', sys.argv[2], sure=300)
    assert 'Success' in s, s
    time.sleep(5)
    ac()
    gorene_kadar('Özet')
    son = time.time() + 30
    while 'GIZLIANAHTAR' not in oku('files/oturum.json') and time.time() < son:
        time.sleep(1)
    assert veri_var() == BEKLENEN, veri_var()
    assert 'GIZLIANAHTAR' not in oku('files/data.json') and 'GIZLIANAHTAR' in oku('files/oturum.json'), 'anahtar ayrılmadı: ' + re.sub(r'GIZLIANAHTAR', '(anahtar)', str({k: v for k, v in json.loads(oku('files/data.json')).items() if k[0] == '_' and k != '_yansi'}))[:300]
    kapat()
    ac()
    gorene_kadar('Özet')
    assert 'GIZLIANAHTAR' in oku('files/oturum.json'), 'yeniden açınca anahtar kayboldu'
    assert 'Process: ' + PAKET not in gunluk(), 'uygulama çöktü'


@deneme('Bozuk kayıt dosyasında önceki kopya, o da bozuksa günlük yedek açılıyor')
def _():
    kapat()
    s = json.dumps(V, ensure_ascii=False)
    yaz('files/data.json.bak', s)
    yaz('files/data.json', s[:len(s) // 2])
    ac()
    gorene_kadar('Kayıtlar kurtarıldı')
    assert veri_var() == BEKLENEN, veri_var()
    kapat()
    yaz('files/data.json', '')
    yaz('files/data.json.bak', s[:100])
    kabuk('rm -f %sfiles/yedek-*' % D)
    yaz('files/yedek-2026-12-01.json', s)
    ac()
    e = gorene_kadar('Kayıtlar kurtarıldı')
    assert '1 Aralık 2026' in e, e[:400]
    assert veri_var() == BEKLENEN, veri_var()


@deneme('Açılışta çöken ekran sürümü bırakılıyor, öncekine dönülüyor')
def _():
    kapat()
    kabuk('rm -rf %sfiles/web %sfiles/web_onceki' % (D, D))
    for f in ('index.html', 'app.css', 'senk.js'):
        yaz('files/web/' + f, open('app/src/main/assets/' + f, encoding='utf-8').read())
    yaz('files/web/app.js', 'throw new Error("deneme"); // BR.acildi(')
    ayar('guncelleme', web_surum=9999, bildirir=True)
    ac(5)
    assert 'name="onay" value="9999"' not in oku('shared_prefs/guncelleme.xml'), 'bozuk sürüm açılmış sayıldı'
    son = time.time() + 45
    while 'ekran 9999 açılmadı' not in gunluk() and time.time() < son:
        time.sleep(2)
    gorene_kadar('Önceki sürüme dönüldü')
    p = oku('shared_prefs/guncelleme.xml')
    assert 'name="kotu" value="9999"' in p and 'name="web_surum" value="0"' in p, p
    # İkinci yol: kullanıcı beklemeden kapatıp açarsa üçüncü açılışta dönülür
    kapat()
    for f in ('index.html', 'app.css', 'senk.js'):
        yaz('files/web/' + f, open('app/src/main/assets/' + f, encoding='utf-8').read())
    yaz('files/web/app.js', 'throw new Error("deneme"); // BR.acildi(')
    ayar('guncelleme', web_surum=9998, bildirir=True)
    for _ in range(3):
        ac(3)
        kapat()
    ac()
    gorene_kadar('Özet')
    assert 'name="kotu" value="9998"' in oku('shared_prefs/guncelleme.xml')


@deneme('Yazı boyutu, dil ve ekran yönü değişince sayfa baştan yüklenmiyor')
def _():
    kapat()
    ac()
    gorene_kadar('Özet')
    n = gunluk().count('ekran oluşturuldu')
    kabuk('settings put system font_scale 1.3')
    time.sleep(2)
    kabuk('settings put system accelerometer_rotation 0; settings put system user_rotation 1')
    time.sleep(3)
    kabuk('settings put system user_rotation 0; settings put system font_scale 1.0')
    time.sleep(3)
    assert n == 1 and gunluk().count('ekran oluşturuldu') == 1, gunluk()[-600:]


@deneme('Ekransız eşitleme çalışıyor, uygulama açılınca kapanıyor')
def _():
    kapat()
    ac(5)
    kabuk('input keyevent 3')
    time.sleep(3)
    kabuk('kill -9 $(pidof %s)' % PAKET)  # sistem belleği boşaltmış gibi: ekran yok, iş kurulu kalır
    time.sleep(2)
    adb('logcat', '-c')
    s = kabuk('cmd jobscheduler run -f %s 21' % PAKET)
    son = time.time() + 60
    while 'arka plan bitti' not in gunluk() and time.time() < son:
        time.sleep(1)
    g = gunluk()
    # Oturum sahte: sunucu kabul etmez; ağ da kapalı; önemli olan sayfanın çalışıp sonucu bildirmesi
    assert 'arka plan bitti: eşitlenemedi' in g, s + g[-600:]
    assert veri_var() == BEKLENEN, veri_var()
    assert 'Process: ' + PAKET not in g, 'uygulama çöktü'


@deneme('Beş gün kapalı kalan telefonda en yeni bildirimler çıkıyor; kilit açıkken ad ve tutar görünmüyor')
def _():
    kapat()
    if API >= 33:
        kabuk('pm grant %s android.permission.POST_NOTIFICATIONS' % PAKET)
    bugun = kabuk('date +%Y-%m-%d').strip()
    import datetime
    g = datetime.date.fromisoformat(bugun)
    gun = lambda n: (g - datetime.timedelta(days=n)).isoformat()
    ogeler = [dict(tarih=gun(4 - i // 3), tur='kira', baslik='Bildirim %02d' % i, metin='1 daire:\nDaire 3 (GizliAd) – 9.999 ₺', daireler=['d03']) for i in range(15)]
    for kilit in (False, True):
        yaz('files/reminders.json', json.dumps(dict(saat=10, items=ogeler), ensure_ascii=False))
        kabuk('rm -f %sshared_prefs/hatirlatma.xml %sfiles/bildirim_log.json' % (D, D))
        yaz('shared_prefs/hatirlatma.xml', "<?xml version='1.0' encoding='utf-8' standalone='yes' ?>\n<map><string name=\"son_kontrol\">%s</string></map>" % gun(5))
        ayar('uygulama', kilit=kilit)
        kapat()
        kabuk('am broadcast -a com.elifapartmani.GUNLUK_KONTROL -n %s/.ReminderReceiver' % PAKET)
        time.sleep(4)
        n = kabuk('dumpsys notification --noredact')
        n = n[:n.find('Archive')] if 'Archive' in n else n
        cikan = sorted(set(re.findall(r'Bildirim (\d\d)', n)))
        assert cikan == ['09', '10', '11', '12', '13', '14'], cikan
        assert ('GizliAd' in n) is not kilit, 'ad görünürlüğü yanlış, kilit=%s' % kilit
        assert oku('files/bildirim_log.json').count('Bildirim') == 15, 'listeye yazılan'
        kabuk('service call notification 1')
        kapat()


@deneme('Kilit açıkken uygulama telefonun kilidini soruyor')
def _():
    kapat()
    kabuk('locksettings set-pin 1234')
    ayar('uygulama', kilit=True)
    ac(4)
    e = ekran()
    assert 'Ödeme Gir' not in e and AD not in e, e[:300]
    if API < 28:  # bu sürümün sanal telefonunda PIN tuşları iptal düğmesine düşüyor; yalnız sorulduğu ve içeriğin gizli olduğu denetlenir
        assert 'kilidini' in e, e[:300]
        kapat()
        kabuk('locksettings clear --old 1234')
        ayar('uygulama', kilit=False)
        return
    for n in range(3):  # sanal telefonda tuşlar bazen iptal düğmesine düşüyor
        time.sleep(3)
        kabuk('input text 1234' if n else 'input keyevent 8 9 10 11')
        kabuk('input keyevent 66')
        time.sleep(4)
        if 'kilit sonucu -1' in gunluk():
            break
        ac(6)
    assert 'kilit sonucu -1' in gunluk(), 'kilit açılamadı'
    gorene_kadar('Özet')
    kabuk('locksettings clear --old 1234')
    ayar('uygulama', kilit=False)


@deneme('Çok kayıtta ve art arda açılışta çökme yok; yedekler alınıyor')
def _():
    kapat()
    for _ in range(4):
        ac(3)
        kabuk('input keyevent 3')
        time.sleep(1)
    l = kabuk('ls %sfiles' % D)
    assert re.search(r'yedek-20\d\d-\d\d-\d\d\.json', l) and '-son.json' in l, l
    assert 'Process: ' + PAKET not in gunluk(), 'uygulama çöktü'
    assert veri_var() == BEKLENEN, veri_var()


print('%d deneme kaldı' % len(KALAN))
sys.exit(1 if KALAN else 0)
