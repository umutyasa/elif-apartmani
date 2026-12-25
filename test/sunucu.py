"""Sahte ortak kayıt sunucusu ve sahte telefonlar. Gerçek Firebase'e hiç istek gitmez, veriler uydurmadır."""
import asyncio, datetime, json, os, pathlib, time

KOK = pathlib.Path(__file__).resolve().parent.parent
YENI = pathlib.Path(os.environ.get('UYGULAMA') or KOK / 'app/src/main/assets') / 'index.html'
ESKI = pathlib.Path(os.environ['ESKI']) / 'index.html' if os.environ.get('ESKI') else None
BUGUN = '2026-12-20T10:00:00'  # denemelerdeki "bugün"; gerçek takvimden bağımsız


class Sunucu:
    """Firestore'un uygulamanın kullandığı kısmı: giriş, toplu yazma, 'şundan sonra değişenler' sorgusu."""

    def __init__(s):
        s.kol, s.n, s.yazilan = {}, 0, []

    def simdi(s):
        s.n += 1
        return (datetime.datetime(2026, 12, 20) + datetime.timedelta(milliseconds=s.n)).strftime('%Y-%m-%dT%H:%M:%S.%fZ')

    def belge(s, kol, kimlik):
        d = s.kol.get(kol, {}).get(kimlik)
        return None if not d or d['silindi'] else json.loads(d['json'])

    def istek(s, tel, url, govde):
        if 'signInWithPassword' in url:
            e = json.loads(govde)['email']
            return 200, json.dumps(dict(email=e, localId=e, idToken='t-' + e, refreshToken='r-' + e, expiresIn='3600'))
        if 'securetoken' in url:
            if tel.oturum_bozuk:
                return 400, json.dumps(dict(error=dict(message='TOKEN_EXPIRED')))
            return 200, json.dumps(dict(id_token='t2', refresh_token='r2', expires_in='3600'))
        if url.endswith(':commit'):
            yazilar = json.loads(govde)['writes']
            for x in yazilar:
                boy = len(json.dumps(x['update']['fields'], ensure_ascii=False).encode())
                if boy > 1048576:
                    return 400, json.dumps(dict(error=dict(status='INVALID_ARGUMENT', message='Document exceeds the maximum allowed size')))
            z = s.simdi()
            for x in yazilar:
                kol, kimlik = x['update']['name'].split('/')[-2:]
                f = x['update']['fields']
                s.kol.setdefault(kol, {})[kimlik] = dict(json=f['json']['stringValue'], silindi=f['silindi']['booleanValue'], kim=f['kim']['stringValue'], zaman=z)
                s.yazilan.append((tel.ad, kol, kimlik))
            return 200, '{}'
        if url.endswith(':runQuery'):
            q = json.loads(govde)['structuredQuery']
            kol = q['from'][0]['collectionId']
            son = q.get('where', {}).get('fieldFilter', {}).get('value', {}).get('timestampValue', '')
            l = sorted((d['zaman'], i, d) for i, d in s.kol.get(kol, {}).items() if d['zaman'] > son)
            return 200, json.dumps([dict(document=dict(name='x/' + kol + '/' + i, fields=dict(json=dict(stringValue=d['json']), silindi=dict(booleanValue=d['silindi']), zaman=dict(timestampValue=z)))) for z, i, d in l])
        return 404, '{}'


SAAT = """(()=>{const G=Date,fark=new G(%s).getTime()-%d;class D extends G{constructor(...a){if(a.length)super(...a);else super(G.now()+fark)}static now(){return G.now()+fark}}window.Date=D})();"""
KOPRU = """
window.Android={
 load:()=>localStorage.getItem('__data')||'', save:(s)=>{localStorage.setItem('__data',s)},
 setReminders:(j)=>{window.__hat=j}, notificationLog:()=>'[]', setWidget:(j)=>{window.__kutucuk=j},
 openUrl:(u)=>{window.__url=u}, versionName:()=>'1.0.0', webVersion:()=>1, backupInfo:()=>'{}', notificationsAllowed:()=>true,
 checkUpdate:()=>{}, copy:()=>{}, shareFile:(c,a,m)=>{window.__dosya={c,a,m}}, exportData:(c,a,m)=>{window.__dosya={c,a,m}},
 yazdir:(h)=>{window.__yazdir=h}, getLock:()=>false, lockAvailable:()=>true, setLock:()=>{}, bekleyenEylem:()=>'',
 http:(id,m,u,b,h)=>{pyHttp(u,b).then(r=>{window.onHttp(id,r.code,r.body)})}
};
"""


class Telefon:
    def __init__(s, ad, sunucu):
        s.ad, s.sunucu = ad, sunucu
        s.gecikme, s.cevrimdisi, s.oturum_bozuk, s.kes_sonra = 0.01, False, False, None
        s.hatalar = []

    async def ac(s, tarayici, veri=None, tarih=BUGUN, w=360, h=740, ayar=None, sayfa=None, bas=None):
        """bas: saatin 'tarih'ten başladığı gerçek an; iki telefonun saati aynı olsun diye ortak verilir."""
        s.ctx = await tarayici.new_context(reduced_motion='reduce', viewport=dict(width=w, height=h), locale='tr-TR', timezone_id='Europe/Istanbul', has_touch=True)
        s.pg = await s.ctx.new_page()
        s.pg.on('pageerror', lambda e: s.hatalar.append(str(e)))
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
        await s.pg.goto(pathlib.Path(sayfa).as_uri())
        await s.pg.wait_for_function("typeof baslat==='function'&&document.getElementById('main').children.length>0")

    async def _http(s, kaynak, url, govde):
        if s.kes_sonra is not None:
            s.kes_sonra -= 1
        if s.cevrimdisi or (s.kes_sonra is not None and s.kes_sonra < 0):
            await asyncio.sleep(0.01)
            return dict(code=0, body='Unable to resolve host')
        await asyncio.sleep(s.gecikme / 2)
        kod, yanit = s.sunucu.istek(s, url, govde)
        await asyncio.sleep(s.gecikme / 2)
        return dict(code=kod, body=yanit)

    async def js(s, kod):
        """Son değeri işlev olan kod kendiliğinden çağrılmasın diye sonuç işlevse yok sayılır."""
        return await s.pg.evaluate("k=>{var r=(0,eval)(k);return typeof r==='function'?null:r}", kod)

    async def bekle(s, ms):
        await s.pg.wait_for_timeout(ms)

    async def giris(s, e):
        return await s.js("girisYap('%s','x').then(r=>r,e=>'HATA: '+e.message)" % e)

    async def esitle(s):
        return await s.js("""(async()=>{var dur=()=>new Promise(r=>setTimeout(r,15));while(SENK.mesgul)await dur();
          await esitle('deneme');while(SENK.mesgul)await dur();return SENK.hata||'tamam'})()""")
