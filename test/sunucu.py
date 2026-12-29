"""Sahte ortak kayıt sunucusu ve sahte telefonlar. Gerçek Firebase'e hiç istek gitmez, veriler uydurmadır."""
import asyncio, datetime, json, os, pathlib, time

KOK = pathlib.Path(__file__).resolve().parent.parent
YENI = pathlib.Path(os.environ.get('UYGULAMA') or KOK / 'app/src/main/assets') / 'index.html'
ESKI = pathlib.Path(os.environ['ESKI']) / 'index.html' if os.environ.get('ESKI') else None
BUGUN = '2026-12-20T10:00:00'  # denemelerdeki "bugün"; gerçek takvimden bağımsız


# Asıl kayıt sayılmayan bölümler: telefon listesi, değişiklik geçmişi, haftalık kopya, fotoğraf kopyaları
YAN_KOL = ('telefonlar', 'gecmis', 'yedek', 'fotolar')


class Sunucu:
    """Firestore'un uygulamanın kullandığı kısmı: giriş, koşullu toplu yazma, 'şundan sonra değişenler' sorgusu, belge okuma.
    Hata biçimleri gerçeğiyle aynı: belge değişmişse 400 FAILED_PRECONDITION, varsa 409 ALREADY_EXISTS, sorgu hatası liste içinde."""

    def __init__(s, tarih=BUGUN, bas=None):
        s.kol, s.yazilan, s.bas, s.son = {}, [], bas or time.time(), None
        s.t0 = datetime.datetime.fromisoformat(tarih) - datetime.timedelta(hours=3)  # telefonların saati Türkiye saati
        s.gec_gorunen, s.en_az_surum, s.istekler = False, 0, 0

    def an(s):
        t = s.t0 + datetime.timedelta(seconds=time.time() - s.bas)
        s.son = t if s.son is None or t > s.son else s.son + datetime.timedelta(microseconds=1000)
        return s.son

    @staticmethod
    def yaz(t, basamak=6):
        return t.strftime('%Y-%m-%dT%H:%M:%S.%f')[:20 + basamak].rstrip('0').rstrip('.') + 'Z'

    def belge(s, kol, kimlik):
        d = s.kol.get(kol, {}).get(kimlik)
        return None if not d or d['silindi'] else json.loads(d['json'])

    def canli(s, kol):
        return {k: json.loads(d['json']) for k, d in s.kol.get(kol, {}).items() if not d['silindi']}

    @staticmethod
    def hata(kod, durum, mesaj):
        return kod, dict(error=dict(code=kod, status=durum, message=mesaj))

    def disari(s, kol, kimlik, d):
        return dict(name='projects/x/databases/(default)/documents/apartman/elif/%s/%s' % (kol, kimlik), createTime=d['ut'], updateTime=d['ut'],
                    fields=dict(json=dict(stringValue=d['json']), kim=dict(stringValue=d['kim']), silindi=dict(booleanValue=d['silindi']), zaman=dict(timestampValue=d['zaman']),
                                **({'surum': dict(integerValue=str(d['surum']))} if d['surum'] is not None else {})))

    def istek(s, tel, url, govde):
        s.istekler += 1
        kod, y = s._istek(tel, url, govde)
        return kod, json.dumps(y)

    def _istek(s, tel, url, govde):
        if 'signInWithPassword' in url:
            e = json.loads(govde)['email']
            return 200, dict(email=e, localId=e, idToken='t-' + e, refreshToken='r-' + e, expiresIn='3600')
        if 'securetoken' in url:
            if tel.oturum_bozuk:
                return s.hata(400, 'INVALID_ARGUMENT', 'TOKEN_EXPIRED')
            return 200, dict(id_token='t2', refresh_token='r2', expires_in='3600')
        if url.endswith(':commit'):
            yazilar = json.loads(govde)['writes']
            for x in [x for x in yazilar if 'delete' in x]:
                kol, kimlik = x['delete'].split('/')[-2:]
                s.kol.get(kol, {}).pop(kimlik, None)
            yazilar = [x for x in yazilar if 'delete' not in x]
            if tel.surumsuz:
                for x in yazilar:
                    x['update']['fields'].pop('surum', None)
            for x in yazilar:
                kol, kimlik = x['update']['name'].split('/')[-2:]
                f, eski, sart = x['update']['fields'], s.kol.get(kol, {}).get(kimlik), x.get('currentDocument')
                if s.en_az_surum and int(f.get('surum', {}).get('integerValue', 0)) < s.en_az_surum:
                    return s.hata(403, 'PERMISSION_DENIED', 'Missing or insufficient permissions.')
                if len(json.dumps(f, ensure_ascii=False).encode()) > 1048576:
                    return s.hata(400, 'INVALID_ARGUMENT', 'Document cannot be written because its size exceeds the maximum allowed size of 1,048,576 bytes.')
                if sart and 'updateTime' in sart and (not eski or eski['ut'] != sart['updateTime']):
                    return s.hata(400, 'FAILED_PRECONDITION', 'the stored version does not match the required base version')
                if sart and sart.get('exists') is False and eski:
                    return s.hata(409, 'ALREADY_EXISTS', 'Document already exists')
            t = s.an()
            z, sonuc = s.yaz(t, 3), []
            for x in yazilar:
                kol, kimlik = x['update']['name'].split('/')[-2:]
                f = x['update']['fields']
                s.kol.setdefault(kol, {})[kimlik] = dict(json=f['json']['stringValue'], silindi=f['silindi']['booleanValue'], kim=f['kim']['stringValue'], zaman=z, ut=s.yaz(t),
                                                         surum=int(f['surum']['integerValue']) if 'surum' in f else None, gizli=s.gec_gorunen)
                if kol not in YAN_KOL:
                    s.yazilan.append((tel.ad, kol, kimlik))
                sonuc.append(dict(updateTime=s.yaz(t), transformResults=[dict(timestampValue=z)]))
            return 200, dict(writeResults=sonuc, commitTime=s.yaz(t))
        if url.endswith(':batchGet'):
            z, l = s.yaz(s.an()), []
            for ad in json.loads(govde)['documents']:
                kol, kimlik = ad.split('/')[-2:]
                d = s.kol.get(kol, {}).get(kimlik)
                l.append(dict(found=s.disari(kol, kimlik, d), readTime=z) if d else dict(missing=ad, readTime=z))
            return 200, l
        if url.endswith(':runQuery'):
            q, z = json.loads(govde)['structuredQuery'], s.yaz(s.an())
            kol = q['from'][0]['collectionId']
            son = saniye(q.get('where', {}).get('fieldFilter', {}).get('value', {}).get('timestampValue', ''))
            islem = q.get('where', {}).get('fieldFilter', {}).get('op')
            l = sorted((saniye(d['zaman']), i, d) for i, d in s.kol.get(kol, {}).items() if (saniye(d['zaman']) < son if islem == 'LESS_THAN' else saniye(d['zaman']) > son) and not d['gizli'])
            if q['orderBy'][0].get('direction') == 'DESCENDING':
                l.reverse()
            l = l[:q.get('limit', len(l))]
            return 200, [dict(document=s.disari(kol, i, d), readTime=z) for _, i, d in l] or [dict(readTime=z)]
        return s.hata(404, 'NOT_FOUND', 'yok')


def saniye(z):
    return datetime.datetime.fromisoformat(z.replace('Z', '+00:00')).timestamp() if z else 0


SAAT = """(()=>{const G=Date,fark=new G(%s).getTime()-%d;class D extends G{constructor(...a){if(a.length)super(...a);else super(G.now()+fark)}static now(){return G.now()+fark}}window.Date=D})();"""
KOPRU = """
window.Android={
 load:()=>{var s=localStorage.getItem('__data')||'',o=localStorage.getItem('__oturum')||'';return o&&s[0]==='{'&&!s.includes('"_oturum":')?'{"_oturum":'+o+(s.length>2?',':'')+s.slice(1):s},
 save:(s)=>{if(window.__yerYok)return false;localStorage.setItem('__data',s);return true},
 oturumOku:()=>localStorage.getItem('__oturum')||'', oturumYaz:(s)=>{if(s)localStorage.setItem('__oturum',s);else localStorage.removeItem('__oturum');return true},
 kurtarilan:()=>window.__kurtar||'', geriDonulen:()=>0, acildi:()=>{window.__acildi=1}, senkZamani:(a)=>{window.__senkZ=a}, denemeKanali:()=>false, setDenemeKanali:()=>{},
 yedekListesi:()=>JSON.stringify([{ad:'yedek-2026-12-20.json',boy:900,zaman:Date.now()},{ad:'yedek-2026-12-19-son.json',boy:900,zaman:Date.now()-86400000},{ad:'yedek-2026-12-18-once-101500.json',boy:900,zaman:Date.now()-2*86400000}]),
 yedekOku:()=>localStorage.getItem('__data'), yedekNokta:()=>{window.__nokta=1;return true}, hepsiniSil:()=>{window.__silindi=1}, pilAyari:()=>{},
 saglik:()=>JSON.stringify({izin:true,kanal:true,pilSerbest:false,kisitli:false,sonKontrol:'2026-12-20',sonArka:Date.now()-3600000,sonSenk:Date.now()-60000,marka:'Xiaomi'}),
 fotoKaydet:(a,b)=>{(window.__foto=window.__foto||{})[a]=b;return true}, fotoOku:(a)=>(window.__foto||{})[a]||'', fotoVar:(a)=>!!(window.__foto||{})[a], fotoKlasor:()=>'file:///yok/', fotoSil:(a)=>{delete (window.__foto||{})[a]},
 setReminders:(j)=>{window.__hat=j}, notificationLog:()=>'[]', setWidget:(j)=>{window.__kutucuk=j},
 openUrl:(u)=>{window.__url=u}, versionName:()=>'1.0.0', webVersion:()=>window.__surum||70, backupInfo:()=>'{}', notificationsAllowed:()=>true,
 checkUpdate:()=>{}, copy:()=>{}, shareFile:(c,a,m)=>{window.__dosya={c,a,m}}, exportData:(c,a,m)=>{window.__dosya={c,a,m}},
 yazdir:(h)=>{window.__yazdir=h}, getLock:()=>false, lockAvailable:()=>true, setLock:()=>{}, bekleyenEylem:()=>'',
 http:(id,m,u,b,h)=>{pyHttp(u,b).then(r=>{window.onHttp(id,r.code,r.body)})}
};
"""


class Telefon:
    def __init__(s, ad, sunucu):
        s.ad, s.sunucu = ad, sunucu
        s.gecikme, s.cevrimdisi, s.oturum_bozuk, s.kes_sonra = 0.01, False, False, None
        s.yanit_kaybi = 0  # sıradaki şu kadar yazma sunucuya ulaşır ama yanıtı telefona dönmez
        s.surumsuz = False  # 62 ve öncesi gibi yazar: belgede sürüm alanı yok
        s.yanitsiz = False  # istek gider, hiç yanıt gelmez
        s.hatalar = []

    async def ac(s, tarayici, veri=None, tarih=BUGUN, w=360, h=740, ayar=None, sayfa=None, bas=None):
        """bas: saatin 'tarih'ten başladığı gerçek an; iki telefonun saati aynı olsun diye ortak verilir."""
        s.ctx = await tarayici.new_context(reduced_motion='reduce', viewport=dict(width=w, height=h), locale='tr-TR', timezone_id='Europe/Istanbul', has_touch=True)
        s.pg = await s.ctx.new_page()
        s.pg.on('pageerror', lambda e: s.hatalar.append(str(e)))
        s.pg.on('console', lambda m: s.hatalar.append(m.text[:300]) if m.text.startswith('ELIF-HATA') or 'Content Security Policy' in m.text else None)
        await s.pg.expose_binding('pyHttp', s._http)
        on = (SAAT % (json.dumps(tarih), int((bas or time.time()) * 1000))) + KOPRU
        for k, v in (ayar or {}).items():
            on += 'localStorage.setItem(%s,%s);' % (json.dumps(k), json.dumps(v))
        if veri is not None:
            on += "if(!localStorage.getItem('__data'))localStorage.setItem('__data',%s);" % json.dumps(json.dumps(veri))
        await s.pg.add_init_script(on)
        await s.git(sayfa or YENI)
        return s

    async def git(s, sayfa):
        """Uygulamayı kapatıp açmak gibi. Tarayıcı yeni sayfada localStorage'ın eski halini verebildiği için kayıt elle taşınır."""
        if s.pg.url.startswith('file:'):
            kayit = await s.pg.evaluate("JSON.stringify(localStorage)")
            await s.pg.add_init_script('if(window===top){var k_=JSON.parse(%s);localStorage.clear();for(var a_ in k_)localStorage.setItem(a_,k_[a_])}' % json.dumps(kayit))
        await s.pg.goto(pathlib.Path(sayfa).as_uri())
        await s.pg.wait_for_function("typeof baslat==='function'&&document.getElementById('main').children.length>0")

    async def _http(s, kaynak, url, govde):
        if s.kes_sonra is not None:
            s.kes_sonra -= 1
        if s.yanitsiz:
            await asyncio.sleep(3600)
        if s.cevrimdisi or (s.kes_sonra is not None and s.kes_sonra < 0):
            await asyncio.sleep(0.01)
            return dict(code=0, body='Unable to resolve host')
        await asyncio.sleep(s.gecikme / 2)
        kod, yanit = s.sunucu.istek(s, url, govde)
        await asyncio.sleep(s.gecikme / 2)
        if s.yanit_kaybi and url.endswith(':commit'):
            s.yanit_kaybi -= 1
            return dict(code=0, body='timeout')
        return dict(code=kod, body=yanit)

    async def js(s, kod):
        """Son değeri işlev olan kod kendiliğinden çağrılmasın diye sonuç işlevse yok sayılır."""
        return await s.pg.evaluate("k=>{var r=(0,eval)(k);return typeof r==='function'?null:r}", kod)

    async def kadar(s, kosul, sure=15):
        """Koşul doğru olana kadar bekler (sayfanın güvenlik kuralı tarayıcının kendi bekleme yöntemini engeller)."""
        son = time.time() + sure
        while not await s.js('!!(%s)' % kosul):
            assert time.time() < son, 'beklenen olmadı: ' + kosul
            await asyncio.sleep(.02)

    async def bekle(s, ms):
        await s.pg.wait_for_timeout(ms)

    async def giris(s, e):
        return await s.js("girisYap('%s','x').then(r=>r,e=>'HATA: '+e.message)" % e)

    async def esitle(s):
        return await s.js("""(async()=>{var dur=()=>new Promise(r=>setTimeout(r,15));while(SENK.mesgul)await dur();
          await esitle('deneme');while(SENK.mesgul)await dur();return SENK.hata||'tamam'})()""")
