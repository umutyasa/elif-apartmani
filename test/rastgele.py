#!/usr/bin/env python3
"""Üç sahte telefon rastgele işlem yapar: ödeme, düzenleme, silme, geri getirme, Günlük, gider, kömür, ayar; arada internet kesilir,
yanıt yolda kaybolur, uygulama kapanıp açılır. Sonunda üçü ve sunucu aynı olmalı, silinmeyen hiçbir kayıt eksilmemeli.
   python3 test/rastgele.py 20 300     20 ayrı deneme, her biri 300 işlem"""
import asyncio, json, random, sys, time
from sunucu import YENI, Sunucu, Telefon
from veri import konaklama, ornek

HAZIR = """
window.F={
 ode:(did,ym,t,id)=>{DB.odemeler.push({id:id,kayit:new Date().toISOString(),daireId:did,tur:'diger',donem:ym,tutar:t,tarih:bugun(),sekil:'Nakit',aciklama:'x',not:''});kaydet()},
 odeNot:(id,v)=>{var o=DB.odemeler.find(x=>x.id===id);if(!o)return 0;o['not']=v;kaydet();return 1},
 odeTutar:(id,v)=>{var o=DB.odemeler.find(x=>x.id===id);if(!o)return 0;o.tutar=v;kaydet();return 1},
 odeSil:(id)=>{if(!DB.odemeler.some(x=>x.id===id))return 0;odemeleriSil(o=>o.id===id);kaydet();return 1},
 geri:(id)=>{if(!DB.silinenler.some(x=>x.id==='s'+id))return 0;geriGetir('s'+id);return 1},
 daire:(did,k,v)=>{daireBul(did)[k]=v;kaydet()},
 kira:(did,v,ay)=>{var r=kiraDegistir(daireBul(did),v,ay);kaydet();return r},
 teslim:(did,id)=>{var d=daireBul(did);d.teslimler=(d.teslimler||[]).concat([{id:id,tur:'giris',tarih:bugun(),not:'',fotolar:[]}]);kaydet()},
 teslimNot:(did,id,v)=>{var t=(daireBul(did).teslimler||[]).find(x=>x.id===id);if(!t)return 0;t['not']=v;kaydet();return 1},
 kon:(id)=>{DB.konaklamalar.push(degDamga({id:id,daire:'2',ad:'M',tel:'',giris:'2026-12-10',cikis:'',cikti:'',ucret:1000,alinan:0,not:''}));kaydet()},
 konYaz:(id,k,v)=>{var o=DB.konaklamalar.find(x=>x.id===id);if(!o)return 0;o[k]=v;degDamga(o);kaydet();return 1},
 konOde:(id,t)=>{var o=DB.konaklamalar.find(x=>x.id===id);if(!o)return 0;KON_ODE(o,t);kaydet();return 1},
 konSil:(id)=>{if(!DB.konaklamalar.some(x=>x.id===id))return 0;DB.konaklamalar=DB.konaklamalar.filter(x=>x.id!==id);DB.konSilinen=(DB.konSilinen||[]).concat([id]);kaydet();return 1},
 gider:(id)=>{DB.giderler.push(degDamga({id:id,kat:'su',tutar:100,tarih:bugun(),aciklama:'',kayit:new Date().toISOString()}));kaydet()},
 giderYaz:(id,v)=>{var o=DB.giderler.find(x=>x.id===id);if(!o)return 0;o.aciklama=v;degDamga(o);kaydet();return 1},
 giderSil:(id)=>{if(!DB.giderler.some(x=>x.id===id))return 0;DB.giderler=DB.giderler.filter(x=>x.id!==id);DB.giderSilinen=(DB.giderSilinen||[]).concat([id]);kaydet();return 1},
 ayar:(k,v)=>{if(k==='kis'||k==='yaz')DB.ayarlar.aidat[k]=v;else DB.ayarlar[k]=v;kaydet()},
 komur:(did,kg)=>{var z=komurSezonAl('2026-2027');z.daireler[did]={kg:kg,tutar:null};kaydet()},
 is:(id,v)=>{var n=DB.notlar.find(x=>x.id===id);if(n)n.metin=v;else DB.notlar.push({id:id,daireId:'d01',metin:v,durum:'bekliyor',tarih:bugun(),kim:kimdir(),fotolar:[]});kaydet()},
 kon_alinan:(id)=>{var o=DB.konaklamalar.find(x=>x.id===id);return o?+o.alinan||0:null},
 ozet:()=>{var s=l=>l.slice().sort((a,b)=>String(a.id||a.sezon).localeCompare(String(b.id||b.sezon))).map(kanon),a=Object.assign({},DB.ayarlar);delete a.bildirimGoruldu;
   return {daireler:s(DB.daireler),odemeler:s(DB.odemeler),notlar:s(DB.notlar),silinenler:s(DB.silinenler),konaklamalar:s(DB.konaklamalar),giderler:s(DB.giderler),komur:s(DB.komur),ayarlar:[kanon(a)]}}
};
window.KON_ODE=window.KON_ODE||function(o,t){o.alinan=(+o.alinan||0)+t;degDamga(o)};1
"""


async def dene(tarayici, tohum, n, kayip=True):
    """kayip: yanıtı yolda kaybolan yazmalar da olsun (bunlarda Günlük ödemesi girilmez; bkz. Aşama 4, ödemelerin tek tek yazılması)."""
    R = random.Random(tohum)
    v = ornek(6, 3)
    v['konaklamalar'] = [konaklama('k%d' % i, '2026-12-1%d' % i) for i in range(3)]
    v['komur'] = [dict(sezon='2026-2027', tonFiyati=16390, petekKg=600, yuvarla=0, sonOdeme='', toplamTon=58, daireler={})]
    srv = Sunucu(bas=time.time())
    tel, iz = [], []
    for ad in 'ABC':
        t = await Telefon(ad, srv).ac(tarayici, v if ad == 'A' else None, bas=srv.bas)
        t.gecikme = 0
        await t.giris(ad.lower() + '@x')
        await t.js(HAZIR)
        tel.append(t)
    var, silinen, yazilan, alinan, say = {'odemeler': set(), 'konaklamalar': {'k0', 'k1', 'k2'}, 'giderler': set(), 'notlar': set(), 'teslim': set()}, set(), {}, {'k0': 0, 'k1': 0, 'k2': 0}, [0]

    def yeni(on):
        say[0] += 1
        return '%s%d' % (on, say[0])

    def deger(kol, kimlik, alan, x):
        yazilan.setdefault((kol, kimlik, alan), []).append(x)

    async def islem(t):
        did, z = 'd0%d' % R.randint(1, 6), R.random()
        sec = lambda kol: R.choice(sorted(var[kol])) if var[kol] else None
        j = json.dumps
        if z < .14:
            i = yeni('p'); var['odemeler'].add(i); await t.js("F.ode('%s','2026-12',%d,'%s')" % (did, R.randint(100, 900), i))
        elif z < .24 and sec('odemeler'):
            i, x = sec('odemeler'), yeni('not')
            if await t.js("F.odeNot('%s','%s')" % (i, x)): deger('odemeler', i, 'not', x)
        elif z < .30 and sec('odemeler'):
            i = sec('odemeler')
            if await t.js("F.odeSil('%s')" % i): silinen.add(i)
        elif z < .33 and silinen:
            i = R.choice(sorted(silinen)); await t.js("F.geri('%s')" % i)
        elif z < .46:
            k, x = R.choice(['telefon', 'elkAbone', 'suAbone', 'kiraci']), yeni('d'); await t.js("F.daire('%s','%s','%s')" % (did, k, x)); deger('daireler', did, k, x)
        elif z < .49:
            await t.js("F.kira('%s',%d,'%s')" % (did, R.randint(80, 200) * 100, R.choice(['2026-12', '2027-01', '2027-02'])))
        elif z < .53:
            i = yeni('t'); var['teslim'].add((did, i)); await t.js("F.teslim('%s','%s')" % (did, i))
        elif z < .60:
            i = yeni('kk'); var['konaklamalar'].add(i); alinan[i] = 0; await t.js("F.kon('%s')" % i)
        elif z < .68 and not kayip:
            i, tutar = sec('konaklamalar'), R.randint(1, 9) * 10
            if await t.js("F.konOde('%s',%d)" % (i, tutar)): alinan[i] += tutar
        elif z < .72:
            i, x = sec('konaklamalar'), yeni('ad')
            if await t.js("F.konYaz('%s','ad','%s')" % (i, x)): deger('konaklamalar', i, 'ad', x)
        elif z < .74 and len(var['konaklamalar']) > 2:
            i = sec('konaklamalar')
            if await t.js("F.konSil('%s')" % i): silinen.add(i)
        elif z < .80:
            i = yeni('g'); var['giderler'].add(i); await t.js("F.gider('%s')" % i)
        elif z < .83 and sec('giderler'):
            i, x = sec('giderler'), yeni('ac')
            if await t.js("F.giderYaz('%s','%s')" % (i, x)): deger('giderler', i, 'aciklama', x)
        elif z < .84 and sec('giderler'):
            i = sec('giderler')
            if await t.js("F.giderSil('%s')" % i): silinen.add(i)
        elif z < .89:
            k, x = R.choice(['kis', 'yaz', 'saat', 'tufe']), R.randint(7, 9000); await t.js("F.ayar('%s',%d)" % (k, x)); deger('ayarlar', '', k, x)
        elif z < .94:
            x = R.randint(100, 5000); await t.js("F.komur('%s',%d)" % (did, x)); deger('komur', did, 'kg', x)
        else:
            i = sec('notlar') if R.random() < .5 and var['notlar'] else yeni('i'); x = yeni('m'); var['notlar'].add(i); await t.js("F.is('%s','%s')" % (i, x)); deger('notlar', i, 'metin', x)

    for adim in range(n):
        t = R.choice(tel)
        await islem(t)
        z = R.random()
        if z < .06:
            t.cevrimdisi = not t.cevrimdisi
        elif z < .09 and kayip:
            t.yanit_kaybi = 1
        elif z < .11:
            await t.git(YENI); await t.js(HAZIR)
        elif z < .55:
            await asyncio.gather(*[x.esitle() for x in R.sample(tel, R.choice([1, 1, 2, 3]))])
    for t in tel:
        t.cevrimdisi, t.yanit_kaybi = False, 0
    for _ in range(4):
        for t in tel:
            r = await t.esitle()
            assert r == 'tamam', '%s eşitlenemedi: %s' % (t.ad, r)
    ozet = [await t.js("F.ozet()") for t in tel]
    sorun = ['%s ve %s telefonunda %s farklı: %s' % (tel[0].ad, tel[i].ad, k, sorted(set(ozet[0][k]) ^ set(ozet[i][k]))[:2]) for i in (1, 2) for k in ozet[0] if ozet[0][k] != ozet[i][k]]
    for t in tel:
        if await t.js("fark().length"):
            sorun.append(t.ad + ' telefonunda gönderilmemiş kayıt kaldı')
        sorun += [t.ad + ' sayfa hatası: ' + h for h in t.hatalar]
    son = json.loads(await tel[0].js("JSON.stringify({odemeler:DB.odemeler,konaklamalar:DB.konaklamalar,giderler:DB.giderler,notlar:DB.notlar,daireler:DB.daireler,ayarlar:DB.ayarlar,komur:DB.komur})"))
    for kol in ('odemeler', 'konaklamalar', 'giderler', 'notlar'):
        olan = {x['id'] for x in son[kol]}
        sorun += ['kaybolan %s %s' % (kol, i) for i in sorted(var[kol] - silinen - olan)]
    tes = {(d['id'], t['id']) for d in son['daireler'] for t in d.get('teslimler', [])}
    sorun += ['kaybolan teslim %s' % (x,) for x in sorted(var['teslim'] - tes)]
    for (kol, i, k), l in yazilan.items():
        x = son['ayarlar']['aidat'][k] if k in ('kis', 'yaz') else son['ayarlar'].get(k) if kol == 'ayarlar' else son['komur'][0]['daireler'].get(i, {}).get('kg') if kol == 'komur' else next((x.get(k) for x in son[kol] if x['id'] == i), None)
        if x is None and i in silinen:
            continue
        if kol == 'odemeler' and k == 'not':
            if not any(p in str(x) for p in l):
                sorun.append('%s %s.%s: %r, yazılanların hiçbiri yok' % (kol, i, k, x))
        elif x not in l:
            sorun.append('%s %s.%s = %r, yazılanlarda yok %r' % (kol, i, k, x, l))
    for i, x in alinan.items():
        g = await tel[0].js("F.kon_alinan('%s')" % i)
        if g is not None and g != x:
            sorun.append('konaklama %s alınan %s, girilen %s' % (i, g, x))
    for d in son['daireler']:
        a = sorted(d.get('kiraArtislari') or [], key=lambda a: a['ay'])
        if a and a[-1]['yeni'] != d['kira']:
            sorun.append('%s kira %s, son artış %s' % (d['id'], d['kira'], a[-1]['yeni']))
    for t in tel:
        await t.ctx.close()
    return sorun


async def main(kac, n):
    from playwright.async_api import async_playwright
    kalan = 0
    async with async_playwright() as p:
        br = await p.chromium.launch()
        for k in range(kac):
            bas = time.time()
            for kayip in (True, False):
                try:
                    s = await dene(br, 1000 + k, n, kayip)
                except Exception as e:
                    s = ['deneme durdu: %s' % str(e)[:300]]
                kalan += bool(s)
                print('%s tohum %d%s (%.0f sn)' % ('✗' if s else '✓', 1000 + k, ' yanıt kaybıyla' if kayip else '', time.time() - bas), *['\n    ' + x[:260] for x in s[:6]], flush=True)
        await br.close()
    return 1 if kalan else 0

if __name__ == '__main__':
    sys.exit(asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 5, int(sys.argv[2]) if len(sys.argv) > 2 else 200)))
