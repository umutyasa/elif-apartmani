"""Hesap, giriş yolları ve eşitleme denemeleri. Her biri tek bir kuralı denetler."""
import json, random, time
from sunucu import ESKI, Sunucu, Telefon
from veri import daire, konaklama, odeme, ornek

DENEMELER = []


def deneme(ad, bilinen=''):
    """bilinen: düzeltmesi sonraki aşamaya bırakılmış hata; kalması yayını durdurmaz."""
    def sar(f):
        DENEMELER.append((ad, f, bilinen))
        return f
    return sar


def esit(a, b, ne=''):
    assert a == b, '%s: beklenen %r, çıkan %r' % (ne, b, a)


class Ortam:
    def __init__(s, tarayici):
        s.t, s.acik = tarayici, []

    async def tel(s, veri=None, **k):
        t = await Telefon('T', Sunucu()).ac(s.t, veri or ornek(), **k)
        s.acik.append(t)
        return t

    async def ikili(s, veri=None, **k):
        srv = Sunucu()
        k.setdefault('bas', time.time())
        a = await Telefon('A', srv).ac(s.t, veri or ornek(), **k)
        esit(await a.giris('a@x'), 'yuklendi', 'ilk telefonun girişi')
        b = await Telefon('B', srv).ac(s.t, **k)
        esit(await b.giris('b@x'), 'cekildi', 'ikinci telefonun girişi')
        s.acik += [a, b]
        return srv, a, b

    async def bitir(s):
        hatalar = [h for t in s.acik for h in t.hatalar]
        for t in s.acik:
            await t.ctx.close()
        s.acik = []
        assert not hatalar, 'sayfa hatası: ' + hatalar[0]


BORC = "daireler().reduce((t,d)=>t+kiraBorclari(d).reduce((x,b)=>x+b.kalan,0),0)"


def borc(did):
    return "kiraBorclari(daireBul('%s')).reduce((t,b)=>t+b.kalan,0)" % did


async def tikla(t, act, kap=''):
    await t.js("(()=>{var b=document.querySelector(%s);if(!b)throw new Error('düğme yok: %s');b.click()})()" % (json.dumps('%s [data-act="%s"]' % (kap, act)), act))


async def yine(t, act, kap='#sheet-body'):
    """Uyarıdan sonraki ikinci dokunuş (uyarı ilk 0,6 saniye dokunuşu saymaz)."""
    await t.bekle(650)
    await tikla(t, act, kap)


async def yaz(t, **alanlar):
    for k, v in alanlar.items():
        await t.js("(()=>{var e=document.getElementById(%s);if(e.type==='checkbox')e.checked=%s;else e.value=%s;e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}))})()"
                   % (json.dumps(k.replace('_', '-')), json.dumps(bool(v)), json.dumps(str(v))))


async def uyari(t):
    return await t.js("(()=>{var u=document.getElementById('uyari-kutu');return u?u.innerText:''})()")


# ---------- Temel hesap ----------
@deneme('Kira ve aidat: ödenmiş aylar temiz, eksik ve geciken aylar doğru')
async def _(o):
    v = ornek(2)
    v['odemeler'] = [x for x in v['odemeler'] if not (x['daireId'] == 'd01' and x['donem'] == '2026-10' and x['tur'] == 'aidat')]
    t = await o.tel(v)
    esit(await t.js("kiraBorclari(daireBul('d01')).map(b=>b.ym+':'+b.kalan)"), ['2026-10:1300', '2026-12:11300'], 'geciken aylar')
    esit(await t.js("[aidatTutar(daireBul('d01'),'2026-05'),aidatTutar(daireBul('d01'),'2026-10'),aidatTutar(daireBul('d01'),'2027-04')]"), [300, 1300, 1300], 'yaz ve kış aidatı')


@deneme('Kömür borcu petek başına 600 kilodan hesaplanıyor')
async def _(o):
    v = ornek(1)
    v['daireler'][0]['petek'] = 4
    v['komur'] = [dict(sezon='2026-2027', tonFiyati=16390, petekKg=600, yuvarla=0, sonOdeme='', toplamTon=58, daireler={})]
    t = await o.tel(v)
    esit(await t.js("komurDurum(daireBul('d01'),DB.komur[0]).beklenen"), 39336, 'kömür borcu')


@deneme('Tutar okuma: nokta, virgül, TL yazısı ve boşluk')
async def _(o):
    t = await o.tel()
    for yazi, beklenen in (('2.400', 2400), ('12.500,50', 12500.5), ('12500.5', 12500.5), ('15 000', 15000), ('10.000 TL', 10000), ('10.000TL', 10000), ('₺10.000', 10000), ('12.000,-', 12000),
                           ('1.250.000', 1250000), ('43,7', 43.7), ('0', 0), ('', 0), ('abc', 0), ('8500 lira', 8500)):
        esit(await t.js('sayi(%s)' % json.dumps(yazi)), beklenen, 'sayi(%s)' % yazi)


# ---------- Kiracı ve kira değişimi ----------
async def kiraci_degistir(t, did, son_ay, giris, kira):
    await t.js("kiraciCikisSayfasi('%s')" % did)
    await yaz(t, c_ay=son_ay)
    await tikla(t, 'cikis-kaydet', '#sheet-body')
    await t.js("YIGIN=[];daireFormu('%s',true)" % did)
    await yaz(t, d_kiraci='Yeni Kiracı', d_bas=giris, d_kira=kira)
    await tikla(t, 'daire-kaydet', '#sheet-body')


@deneme('Yeni kiracı farklı kirayla girince eski aylar borçlu görünmüyor')
async def _(o):
    v = ornek(1)
    t = await o.tel(v)
    await t.js("DB.odemeler.push({id:'x1',daireId:'d01',tur:'kira',donem:'2026-12',tutar:0,tarih:'2026-12-01',kayit:'x'});IDX=null")
    await kiraci_degistir(t, 'd01', '2026-11', '2026-12-01', '20.000')
    esit(await t.js("[kiraTutari(daireBul('d01'),'2026-11'),kiraTutari(daireBul('d01'),'2026-12'),daireBul('d01').kira]"), [10000, 20000, 20000], 'aya göre kira')
    esit(await t.js("kiraBorclari(daireBul('d01')).map(b=>b.ym)"), ['2026-12'], 'geciken ay')


@deneme('Boş dairenin kirası değişince çıkan kiracının geçmişi değişmiyor')
async def _(o):
    t = await o.tel(ornek(1))
    await t.js("kiraciCikisSayfasi('d01')")
    await yaz(t, c_ay='2026-11')
    await tikla(t, 'cikis-kaydet', '#sheet-body')
    await t.js("YIGIN=[];daireFormu('d01')")
    await yaz(t, d_kira='15.000')
    await tikla(t, 'daire-kaydet', '#sheet-body')
    esit(await t.js(borc('d01')), 0, 'çıkan kiracının borcu')
    await t.js("YIGIN=[];daireFormu('d01',true)")
    await yaz(t, d_kiraci='Yeni Kiracı', d_bas='2027-01-01', d_kira='20.000')
    await tikla(t, 'daire-kaydet', '#sheet-body')
    esit(await t.js("['2026-11','2027-01'].map(a=>kiraTutari(daireBul('d01'),a))"), [10000, 20000], 'aya göre kira')
    esit(await t.js(borc('d01')), 0, 'kiracı değiştikten sonraki borç')


@deneme('Düzenle’de kira değişince seçilen aydan itibaren geçerli oluyor')
async def _(o):
    t = await o.tel(ornek(1))
    await t.js("daireFormu('d01')")
    esit(await t.js("document.getElementById('kira-soru').hidden"), True, 'kira aynıyken soru')
    await yaz(t, d_kira='12.000')
    esit(await t.js("document.getElementById('kira-soru').hidden"), False, 'kira değişince soru')
    esit(await t.js("document.getElementById('d-kiraay').value"), '2026-12', 'önerilen ay')
    await tikla(t, 'daire-kaydet', '#sheet-body')
    esit(await t.js("[kiraTutari(daireBul('d01'),'2026-11'),kiraTutari(daireBul('d01'),'2026-12')]"), [10000, 12000], 'aya göre kira')
    esit(await t.js("kiraBorclari(daireBul('d01')).map(b=>b.ym+':'+b.kalan)"), ['2026-12:13300'], 'borç')


@deneme('Düzenle’de “yanlış yazılmıştı” seçilince bütün aylar düzeliyor')
async def _(o):
    t = await o.tel(ornek(1))
    await t.js("daireFormu('d01')")
    await yaz(t, d_kira='12.000', d_kiraduz=True)
    assert '11' in await t.js("document.getElementById('kira-etki').innerText"), 'etkilenen ay sayısı yazmıyor'
    await tikla(t, 'daire-kaydet', '#sheet-body')
    esit(await t.js("[kiraTutari(daireBul('d01'),'2026-03'),(daireBul('d01').kiraArtislari||[]).length]"), [12000, 0], 'geçmiş kira')


@deneme('Kayıtlı artıştan daha eski bir aya kira yazılamıyor')
async def _(o):
    v = ornek(1)
    v['daireler'][0].update(kira=10000, kiraArtislari=[dict(ay='2026-10', eski=8000, yeni=10000)])
    t = await o.tel(v)
    await t.js("daireFormu('d01')")
    await yaz(t, d_kira='12.000', d_kiraay='2026-08')
    await tikla(t, 'daire-kaydet', '#sheet-body')
    esit(await t.js("daireBul('d01').kira"), 10000, 'kira değişmemeli')
    await yaz(t, d_kiraay='2026-12')
    await tikla(t, 'daire-kaydet', '#sheet-body')
    esit(await t.js("['2026-09','2026-11','2026-12'].map(a=>kiraTutari(daireBul('d01'),a))"), [8000, 10000, 12000], 'aya göre kira')


@deneme('Başka alan değişince kira sorusu çıkmıyor, kira geçmişi aynı kalıyor')
async def _(o):
    v = ornek(1)
    v['daireler'][0]['kiraArtislari'] = [dict(ay='2026-10', eski=8000, yeni=10000)]
    t = await o.tel(v)
    await t.js("daireFormu('d01')")
    await yaz(t, d_tel='0500 000 11 22', d_petek='5')
    await tikla(t, 'daire-kaydet', '#sheet-body')
    esit(await t.js("[daireBul('d01').telefon,daireBul('d01').petek,JSON.stringify(daireBul('d01').kiraArtislari)]"), ['0500 000 11 22', 5, '[{"ay":"2026-10","eski":8000,"yeni":10000}]'], 'kayıt')


@deneme('“Daire boş” işaretlenince kiracı çıkışı açılıyor, borç silinmiyor')
async def _(o):
    v = ornek(1, odenen_son_ay=8)
    t = await o.tel(v)
    once = await t.js(borc('d01'))
    assert once > 0
    await t.js("daireFormu('d01')")
    await yaz(t, d_bos=True, d_not='Boyanacak')
    await tikla(t, 'daire-kaydet', '#sheet-body')
    esit(await t.js("[daireBul('d01').bos,daireBul('d01').not,document.getElementById('sheet-title').innerText.includes('kiracı çıkışı')]"), [False, 'Boyanacak', True], 'çıkış sayfası')
    await yaz(t, c_ay='2026-12')
    await tikla(t, 'cikis-kaydet', '#sheet-body')
    esit(await t.js("[daireBul('d01').bos,daireBul('d01').eskiKiracilar.length,daireBul('d01').eskiKiracilar[0].ad]"), [True, 1, 'Kiracı 1'], 'çıkış kaydı')
    esit(await t.js(borc('d01')), once, 'borç')


@deneme('“Kiraya verilmiyor” seçimi kiracı çıkışından sonra korunuyor')
async def _(o):
    t = await o.tel(ornek(1))
    await t.js("daireFormu('d01')")
    await yaz(t, d_ortak=True)
    await tikla(t, 'daire-kaydet', '#sheet-body')
    await tikla(t, 'cikis-kaydet', '#sheet-body')
    esit(await t.js("[daireBul('d01').bos,daireBul('d01').ortak]"), [True, True], 'durum')


@deneme('Hiç kullanılmamış daire doğrudan boş yapılabiliyor')
async def _(o):
    v = ornek(1, odenen_son_ay=0)
    v['daireler'][0]['kiraci'] = ''
    t = await o.tel(v)
    await t.js("daireFormu('d01')")
    await yaz(t, d_bos=True)
    await tikla(t, 'daire-kaydet', '#sheet-body')
    esit(await t.js("[daireBul('d01').bos,(daireBul('d01').eskiKiracilar||[]).length,YIGIN.length]"), [True, 0, 0], 'durum')


# ---------- Ödeme girişi ----------
async def odeme_gir(t, did, tur, ay, tutar, tarih='2026-12-20'):
    await t.js("YIGIN=[];odemeFormu({daireId:'%s',tur:'%s',ay:'%s',sezon:'%s'})" % (did, tur, ay, ay))
    await yaz(t, o_tutar=tutar, o_tarih=tarih)
    await tikla(t, 'odeme-kaydet', '#sheet-body')


SAY = "DB.odemeler.length"


@deneme('Olağan ödeme tek dokunuşta kaydediliyor')
async def _(o):
    t = await o.tel()
    n = await t.js(SAY)
    await odeme_gir(t, 'd01', 'kira', '2026-12', '10.000')
    await odeme_gir(t, 'd01', 'aidat', '2026-12', '500')
    await odeme_gir(t, 'd01', 'aidat', '2026-12', '800')
    await odeme_gir(t, 'd01', 'diger', '', '750')
    esit(await t.js(SAY), n + 4, 'kayıt sayısı')


@deneme('Ödenmiş aya ikinci ödeme uyarıyor, ikinci dokunuşta kaydediyor')
async def _(o):
    t = await o.tel()
    n = await t.js(SAY)
    await odeme_gir(t, 'd01', 'kira', '2026-11', '10.000')
    esit(await t.js(SAY), n, 'uyarıdan önce kayıt')
    assert 'zaten ödenmiş' in await uyari(t), 'uyarı metni: ' + await uyari(t)
    esit(await t.js("document.getElementById('o-tutar').value"), '10.000', 'form korunmalı')
    await tikla(t, 'odeme-kaydet', '#sheet-body')
    esit(await t.js(SAY), n, 'çift dokunuşta kayıt')
    await yine(t, 'odeme-kaydet')
    esit(await t.js(SAY), n + 1, 'onaydan sonra kayıt')


@deneme('Fazla, çok düşük ve ileri tarihli ödeme uyarıyor; düzeltince uyarı kalkıyor')
async def _(o):
    t = await o.tel()
    n = await t.js(SAY)
    for tutar, tarih, soz in (('100.000', '2026-12-20', 'fazla'), ('10', '2026-12-20', 'düşük'), ('10.000', '2062-12-20', '2062')):
        await odeme_gir(t, 'd01', 'kira', '2026-12', tutar, tarih)
        assert soz in await uyari(t), '%s için uyarı yok: %s' % (tutar, await uyari(t))
    await yaz(t, o_tarih='2026-12-20')
    esit(await uyari(t), '', 'düzeltince uyarı')
    esit(await t.js("document.querySelector('#sheet-body [data-act=odeme-kaydet]').innerText"), 'Kaydet', 'düğme yazısı')
    await tikla(t, 'odeme-kaydet', '#sheet-body')
    esit(await t.js(SAY), n + 1, 'kayıt')


@deneme('Var olan ödemeyi düzenlerken kendisi çift sayılmıyor')
async def _(o):
    t = await o.tel()
    await t.js("odemeFormu({id:'od0111k'})")
    await yaz(t, o_not='Elden')
    await tikla(t, 'odeme-kaydet', '#sheet-body')
    esit(await t.js("DB.odemeler.filter(o=>o.id==='od0111k')[0].not"), 'Elden', 'not')


@deneme('Hızlı kayıt: ödenmiş aya tutarla yazılınca uyarıyor')
async def _(o):
    t = await o.tel(ornek(5, odenen_son_ay=12))
    await t.js("S.tab='ozet';ciz();document.getElementById('komut').value='1 kira 10000';komutCalistir()")
    assert 'zaten ödenmiş' in await uyari(t), 'uyarı yok'
    await t.js("YIGIN=[];sayfaCiz();document.getElementById('komut').value='2 aidat 1300';komutCalistir()")
    assert 'zaten ödenmiş' in await uyari(t), 'aidatta uyarı yok'


@deneme('✓ düğmesi ekranda görünen aya yazıyor')
async def _(o):
    t = await o.tel()
    await t.js("S.tab='daireler';S.ay='2026-12';ciz();S.ay='2027-01'")
    await tikla(t, 'hizli-odendi', '#main')
    esit(await t.js("DB.odemeler.slice(-1)[0].donem"), '2026-12', 'dönem')


@deneme('Apartman resminde her daire doğru renkte, dokununca açılıyor')
async def _(o):
    v = ornek()
    v['daireler'][3].update(bos=True, kiraci='')
    v['daireler'][4].update(ortak=True, kiraci='')
    v['odemeler'] += [odeme('ek1', 'd01', 'kira', '2026-12', 10000, '2026-12-15'), odeme('ek2', 'd01', 'aidat', '2026-12', 1300, '2026-12-15')]
    t = await o.tel(v)
    await t.js("S.tab='ozet';S.ay='2026-12';ciz()")
    esit(await t.js("[...document.querySelectorAll('.pencere')].map(e=>e.className.split(' ')[1]+' '+e.textContent)"),
         ['p-odendi 1', 'p-gecikti 2', 'p-gecikti 3', 'p-yok 4', 'p-ortak 5'], 'pencereler')
    await tikla(t, 'daire-ac', '.cephe')
    esit(await t.js("document.getElementById('sheet-title').textContent"), 'Daire 1', 'açılan sayfa')


@deneme('Emoji resme çevrilince yazı ve alanlar bozulmuyor')
async def _(o):
    t = await o.tel()
    esit(await t.js('''(()=>{var d=document.createElement('div');d.innerHTML=resimli('<b title="🏠 ev">🌙 2 gece</b><input value="💰 5"><option>✅ x</option>');
        return [d.textContent,d.querySelector('b').title,d.querySelector('input').value,d.querySelectorAll('.e3').length]})()'''), ['🌙 2 gece✅ x', '🏠 ev', '💰 5', 1], 'emoji')
    esit(await t.js("[...new Set([...Object.keys(BILDIRIM_EMOJI).map(k=>BILDIRIM_EMOJI[k])].map(e=>resimli(e).startsWith('<i')))].join()"), 'true', 'resmi olmayan emoji')


@deneme('Gider ve konaklamada olağan dışı tutar uyarıyor')
async def _(o):
    v = ornek()
    v['konaklamalar'] = [konaklama('k%d' % i, '2026-11-%02d' % (i * 3 + 1), '2026-11-%02d' % (i * 3 + 2), '2026-11-%02d' % (i * 3 + 2), daire=str(i + 1)) for i in range(4)]
    t = await o.tel(v)
    await t.js("giderFormu(null)")
    await yaz(t, gd_tutar='450', gd_tarih='2062-01-01')
    await tikla(t, 'gider-kaydet', '#sheet-body')
    assert '2062' in await uyari(t), 'gider tarihi uyarısı yok'
    await t.js("YIGIN=[];konFormu(null)")
    await yaz(t, kn_daire='2', kn_ad='Misafir', kn_giris='2026-12-20', kn_ucret='15')
    await tikla(t, 'kon-kaydet', '#sheet-body')
    assert 'ücret' in (await uyari(t)).lower(), 'gecelik ücret uyarısı yok'
    esit(await t.js("[DB.giderler.length,DB.konaklamalar.length]"), [0, 4], 'kayıt sayısı')
    await yaz(t, kn_ucret='1.500')
    await tikla(t, 'kon-kaydet', '#sheet-body')
    esit(await t.js("DB.konaklamalar.length"), 5, 'düzeltince kayıt')


# ---------- Ay dönümü, aidat, yedek uyarısı ----------
@deneme('Ay değişince ekran yeni aya geçiyor, bilerek seçilen eski ay kalıyor')
async def _(o):
    t = await o.tel(tarih='2026-11-30T23:59:57')
    await t.js("S.tab='daireler';ciz()")
    await t.bekle(3500)
    await t.js("onAppResume()")
    esit(await t.js("[S.ay,document.getElementById('donem-label').textContent]"), ['2026-12', 'Aralık 2026'], 'dönem')
    t = await o.tel(tarih='2026-12-31T23:59:57')
    await t.js("S.tab='daireler';S.ay='2026-09';ciz()")
    await t.bekle(3500)
    await t.js("onAppResume()")
    esit(await t.js("S.ay"), '2026-09', 'bilerek seçilen ay')


@deneme('Aidat değişince kaç ayın etkilendiği önceden söyleniyor')
async def _(o):
    t = await o.tel()
    await t.js("S.tab='ayarlar';ciz()")
    await yaz(t, ad_kis='1.600')
    await tikla(t, 'aidat-kaydet', '#main')
    u = await uyari(t)
    # 5 daire × (Ocak, Şubat, Mart, Nisan, Ekim, Kasım) ödenmişti; Aralık zaten borçluydu
    assert '5 daire' in u and '30 ay' in u and '9.000' in u, u
    esit(await t.js("DB.ayarlar.aidat.kis"), 1300, 'onaydan önce')
    await yine(t, 'aidat-kaydet', '#main')
    esit(await t.js("DB.ayarlar.aidat.kis"), 1600, 'onaydan sonra')
    await tikla(t, 'aidat-kaydet', '#main')
    esit(await uyari(t), '', 'değişiklik yokken uyarı')


@deneme('Yedek yükleme uyarısı silinecek kayıtları ve öbür telefonları söylüyor')
async def _(o):
    srv, a, b = await o.ikili()
    yedek = await a.js("JSON.stringify(temizVeri())")
    await a.js("EYLEM['hizli-odendi']({dataset:{id:'d02'}});DB.konaklamalar.push({id:'k9',daire:'2',giris:'2026-12-19',ucret:1500});1")
    await a.pg.evaluate('t=>window.onImport(t)', yedek)
    m = await a.js("document.getElementById('sheet-body').innerText")
    assert '2 ödeme' in m and '1 konaklama' in m and 'öbür telefon' in m.lower(), m


# ---------- Günlük ----------
def ay_ozeti(ay):
    return """(()=>{S.ay='%s';S.tab='gunluk';ciz();var k=[...document.querySelectorAll('.gb-ozet .gb-kutu b')].map(x=>sayi(x.innerText));
      return {kaz:k[0],tahsil:k[1],kalan:k[2],gece:[...document.querySelectorAll('.gb-ozet .gb-cip')].map(x=>x.innerText).filter(x=>/gece/.test(x)).map(x=>parseInt(x.replace(/\\D/g,''),10))[0]}})()""" % ay


@deneme('Aydan aya süren konaklama her aya kendi gecesiyle yazılıyor')
async def _(o):
    v = ornek()
    v['konaklamalar'] = [konaklama('k1', '2026-11-16', alinan=30000)]
    t = await o.tel(v)  # 20 Aralık: 15 gece Kasım, 19 gece Aralık
    esit(await t.js(ay_ozeti('2026-11')), dict(kaz=22500, tahsil=22500, kalan=0, gece=15), 'Kasım')
    esit(await t.js(ay_ozeti('2026-12')), dict(kaz=28500, tahsil=7500, kalan=21000, gece=19), 'Aralık')
    esit(await t.js("konToplam(DB.konaklamalar[0])"), 51000, 'konaklama toplamı')


@deneme('Rastgele 300 konaklamada ayların toplamı yıla, yılların toplamı konaklamaya eşit')
async def _(o):
    R = random.Random(7)
    ks = []
    for i in range(300):
        g = '20%02d-%02d-%02d' % (R.choice([25, 26, 26, 26]), R.randint(1, 12), R.randint(1, 28))
        if g > '2026-12-20':
            g = '2026-12-01'
        ks.append(dict(id='r%d' % i, daire=str(i), giris=g, gece=R.choice([0, 1, 2, 5, 29, 31, 40, 95, None]), ucret=R.choice([1000, 1500, 2350.5]), oran=R.choice([0, .3, 1, 1.4])))
    t = await o.tel()
    r = await t.pg.evaluate("""ks=>{DB.konaklamalar=ks.map(k=>{var c=k.gece===null?'':gunEkle(k.giris,k.gece);if(c>bugun())c='';var x={id:k.id,daire:k.daire,ad:'',tel:'',giris:k.giris,cikis:c,cikti:c,ucret:k.ucret};x.alinan=Math.round(konToplam(x)*k.oran);return x});
      var kotu=[];DB.konaklamalar.forEach(k=>{var T={kaz:0,al:0,g:0},Y={kaz:0,al:0,g:0};
        for(var y=2025;y<=2027;y++){var A={kaz:0,al:0,g:0};for(var m=1;m<=12;m++){var a=y+'-'+pad(m);A.kaz+=konKazanc(k,a);A.al+=konAlinan(k,a);A.g+=konGeceKap(k,a)}
          if(Math.abs(A.kaz-konKazanc(k,''+y))>.01||Math.abs(A.al-konAlinan(k,''+y))>.01||A.g!==konGeceKap(k,''+y))kotu.push([k.giris,k.cikti,y,'ay≠yıl']);
          Y.kaz+=konKazanc(k,''+y);Y.al+=konAlinan(k,''+y);Y.g+=konGeceKap(k,''+y)}
        if(Math.abs(Y.kaz-konToplam(k))>.01||Math.abs(Y.al-(+k.alinan||0))>.01||Y.g!==konGece(k))kotu.push([k.giris,k.cikti,Y.kaz,konToplam(k),Y.al,k.alinan])});return kotu.slice(0,5)}""", ks)
    esit(r, [], 'tutmayan konaklamalar')


@deneme('Yılbaşından sonra yeni yılın Günlük kartı açılıyor, eski yıl doğru kalıyor')
async def _(o):
    v = ornek()
    v['konaklamalar'] = [konaklama('k1', '2026-12-25'), konaklama('k2', '2026-12-28', '2027-01-03', '2027-01-03', daire='7', alinan=9000)]
    yil = "(()=>{S.ay='%s-01';S.tab='gunluk';ciz();var k=[...document.querySelectorAll('.gb-bolum')].filter(x=>/yıllık/.test(x.innerText))[0];return k?[...k.querySelectorAll('.gb-kutu b')].map(x=>sayi(x.innerText)):null})()"
    t = await o.tel(v, tarih='2027-01-05T10:00:00')
    # k1: 7 gece 2026, 4 gece 2027 · k2: 4 gece 2026, 2 gece 2027 (9.000 ₺ alındı)
    esit(await t.js(yil % 2026), [16500, 6000, 10500], '2026 kartı')
    esit(await t.js(yil % 2027), [9000, 3000, 6000], '2027 kartı')
    t = await o.tel(v, tarih='2027-01-01T09:00:00')
    esit(await t.js("S.ay"), '2027-01', '1 Ocak’ta açılan ay')
    assert await t.js(yil % 2027) is not None, '1 Ocak’ta 2027 kartı yok'


@deneme('Günlük kutularından açılan liste, kutudaki tutarla aynı')
async def _(o):
    v = ornek()
    v['konaklamalar'] = [konaklama('k1', '2026-11-16', alinan=30000), konaklama('k2', '2026-12-05', '2026-12-08', '2026-12-08', daire='9', alinan=2000), konaklama('k3', '2026-12-28', '2027-01-04', daire='12')]
    t = await o.tel(v)
    r = await t.js("""(()=>{S.ay='2026-12';S.tab='gunluk';ciz();return [...document.querySelectorAll('.gb-kutu')].map(b=>{var kutu=sayi(b.querySelector('b').innerText);konListeSayfasi(b.dataset.tip,b.dataset.kap);
      var l=sayi(document.querySelector('.gb-sayfa-ust b').innerText);YIGIN=[];sayfaCiz();return [b.dataset.tip+' '+b.dataset.kap,kutu,l]}).filter(x=>x[1]!==x[2])})()""")
    esit(r, [], 'tutmayan kutular')


@deneme('Günlük “Geri al”, eşitlemeden sonra da çalışıyor')
async def _(o):
    v = ornek()
    v['konaklamalar'] = [konaklama('k1', '2026-12-10', alinan=1000)]
    srv, a, b = await o.ikili(v)
    await a.js("EYLEM['kon-cikti']({dataset:{k:'k1'}});window.__geri=toastGeriAl")
    await a.esitle()
    await b.js("DB.ayarlar.saat=9;kaydetYerel()")
    await b.esitle()
    await a.esitle()
    await a.js("__geri()")
    esit(await a.js("DB.konaklamalar[0].cikti"), '', 'çıkış geri alındı')
    await a.js("EYLEM['kon-odeme']({dataset:{k:'k1'}});document.getElementById('ko-tutar').value='2.000';EYLEM['kon-odeme-kaydet']({dataset:{k:'k1'}});window.__geri=toastGeriAl")
    await a.esitle()
    await b.esitle()
    await b.js("var k=DB.konaklamalar[0];k.alinan+=500;degDamga(k);kaydetYerel()")
    await b.esitle()
    await a.esitle()
    await a.js("__geri()")
    await a.esitle()
    await b.esitle()
    esit([await a.js("DB.konaklamalar[0].alinan"), await b.js("DB.konaklamalar[0].alinan")], [1500, 1500], 'geri alınan ödeme, öbür telefonun 500’ü kalmalı')


# ---------- Eşitleme ----------
@deneme('Ödeme öbür telefona geçiyor')
async def _(o):
    srv, a, b = await o.ikili()
    await a.js("EYLEM['hizli-odendi']({dataset:{id:'d01'}})")
    await a.esitle()
    await b.esitle()
    esit(await b.js("DB.odemeler.filter(o=>o.daireId==='d01'&&o.donem==='2026-12').length"), 2, 'kira ve aidat')


@deneme('Farklı daireler aynı anda, biri internetsizken değişince ikisi de kalıyor')
async def _(o):
    srv, a, b = await o.ikili()
    b.cevrimdisi = True
    await a.js("daireBul('d01').telefon='0500 000 11 11';kaydetYerel()")
    await b.js("daireBul('d02').telefon='0500 000 22 22';EYLEM['hizli-odendi']({dataset:{id:'d02'}})")
    await a.esitle()
    await b.esitle()
    b.cevrimdisi = False
    await b.esitle()
    await a.esitle()
    for t in (a, b):
        esit(await t.js("[daireBul('d01').telefon,daireBul('d02').telefon,DB.odemeler.filter(o=>o.daireId==='d02'&&o.donem==='2026-12').length]"), ['0500 000 11 11', '0500 000 22 22', 2], t.ad)


@deneme('Konaklama ve gider iki telefonda birleşiyor, silinen geri gelmiyor')
async def _(o):
    v = ornek()
    v['konaklamalar'] = [konaklama('k0', '2026-12-01', '2026-12-03', '2026-12-03')]
    srv, a, b = await o.ikili(v)
    await a.js("DB.konaklamalar.push(degDamga({id:'ka',daire:'2',giris:'2026-12-19',ucret:1500,cikti:''}));DB.konaklamalar=DB.konaklamalar.filter(k=>k.id!=='k0');DB.konSilinen.push('k0');kaydetYerel()")
    await b.js("DB.konaklamalar.push(degDamga({id:'kb',daire:'7',giris:'2026-12-18',ucret:1500,cikti:''}));DB.giderler.push(degDamga({id:'gb',kat:'su',tutar:500,tarih:'2026-12-18'}));kaydetYerel()")
    for _ in range(3):
        await a.esitle()
        await b.esitle()
    for t in (a, b):
        esit(await t.js("[DB.konaklamalar.map(k=>k.id).sort().join(),DB.giderler.map(g=>g.id).join()]"), ['ka,kb', 'gb'], t.ad)


@deneme('Yayındaki sürümden geçiş ortak kayda hiçbir şey yazmıyor')
async def _(o):
    assert ESKI, 'önceki sürümün yolu verilmedi (ESKI)'
    v = ornek()
    v['konaklamalar'] = [konaklama('k0', '2026-12-01', '2026-12-03', '2026-12-03'), konaklama('k1', '2026-12-10')]
    v['komur'] = [dict(sezon='2026-2027', tonFiyati=16390, petekKg=600, yuvarla=0, sonOdeme='', toplamTon=58, daireler={})]
    srv = Sunucu()
    a = await Telefon('A', srv).ac(o.t, v, sayfa=ESKI)
    b = await Telefon('B', srv).ac(o.t, sayfa=ESKI)
    o.acik += [a, b]
    await a.giris('a@x')
    await b.giris('b@x')
    await a.esitle()
    await b.esitle()
    await a.js("DB.ayarlar.aidat.kis=1600;kaydetYerel()")  # b bunu henüz almadı
    await a.esitle()
    n = len(srv.yazilan)
    await b.git(__import__('sunucu').YENI)
    await b.esitle()
    esit(len(srv.yazilan), n, 'geçişte yazılan kayıt')
    esit(await b.js("[DB.ayarlar.aidat.kis,DB.konaklamalar.length,DB.odemeler.length,DB.komur.length]"), [1600, 2, 110, 1], 'geçişten sonra kayıtlar')


# ---------- Düzeltmesi sonraki aşamalarda ----------
@deneme('Eski bilgiyle duran telefon ortak ayarları ezmiyor (K1)', bilinen='Aşama 2')
async def _(o):
    srv, a, b = await o.ikili()
    await a.js("DB.ayarlar.aidat.kis=1600;kaydetYerel()")
    await a.esitle()
    await b.js("DB.ayarlar.saat=9;kaydetYerel()")
    await b.esitle()
    esit(srv.belge('genel', 'ayar')['ayarlar']['aidat']['kis'], 1600, 'sunucudaki kış aidatı')


@deneme('Aynı dairede iki telefondan farklı bilgi birleşiyor (K1)', bilinen='Aşama 2')
async def _(o):
    srv, a, b = await o.ikili()
    await a.js("daireBul('d03').telefon='0500 000 33 33';kaydetYerel()")
    await b.js("daireBul('d03').kiraciNot='Kapı kilidi değişti';kaydetYerel()")
    await a.esitle()
    await b.esitle()
    await a.esitle()
    d = srv.belge('daireler', 'd03')
    esit([d['telefon'], d.get('kiraciNot')], ['0500 000 33 33', 'Kapı kilidi değişti'], 'daire')


@deneme('Kaydettikten hemen sonraki ikinci değişiklik kaybolmuyor (K2)', bilinen='Aşama 2')
async def _(o):
    srv, a, b = await o.ikili()
    a.gecikme = 0.6
    await a.js("daireBul('d02').telefon='0500 000 00 01';kaydet()")
    await a.bekle(1500 + 900)
    await a.js("daireBul('d02').petek=9;kaydet()")
    await a.bekle(7000)
    esit(await a.js("daireBul('d02').petek"), 9, 'petek')


@deneme('Giriş yarıda kesilince ortak kayıt bozulmuyor (K3)', bilinen='Aşama 2')
async def _(o):
    srv, a, b = await o.ikili()
    await b.js("cikisYap()")
    await a.js("daireBul('d01').petek=9;kaydetYerel()")
    await a.esitle()
    b.kes_sonra = 3
    await b.giris('b@x')
    b.kes_sonra = None
    await b.esitle()
    esit(srv.belge('daireler', 'd01')['petek'], 9, 'sunucudaki petek')


@deneme('Oturum düşükken girilen ödeme kaybolmuyor (K3)', bilinen='Aşama 2')
async def _(o):
    srv, a, b = await o.ikili()
    b.oturum_bozuk = True
    await b.js("DB._oturum.bitis=0")
    await b.esitle()
    await b.js("EYLEM['hizli-odendi']({dataset:{id:'d04'}})")
    b.oturum_bozuk = False
    await b.giris('b@x')
    esit(await b.js("DB.odemeler.filter(o=>o.daireId==='d04'&&o.donem==='2026-12').length"), 2, 'ödeme')


@deneme('Tek büyük kayıt öbür kayıtların gitmesini engellemiyor (Y3)', bilinen='Aşama 2')
async def _(o):
    srv, a, b = await o.ikili()
    await a.js("daireBul('d05').teslimler=[{id:'t',tur:'giris',tarih:bugun(),fotolar:[{ad:'f',k:'A'.repeat(1100000)}]}];EYLEM['hizli-odendi']({dataset:{id:'d02'}})")
    await a.esitle()
    esit(len([1 for d in srv.kol['odemeler'].values() if not d['silindi'] and json.loads(d['json'])['donem'] == '2026-12']), 2, 'giden ödeme')


@deneme('Silinip yedekten dönen konaklama iki telefonda aynı (N2)', bilinen='Aşama 2')
async def _(o):
    v = ornek()
    v['konaklamalar'] = [konaklama('k0', '2026-12-01', '2026-12-03', '2026-12-03')]
    srv, a, b = await o.ikili(v)
    yedek = await a.js("JSON.stringify(temizVeri())")
    await a.js("DB.konaklamalar=[];DB.konSilinen=['k0'];kaydetYerel()")
    await a.esitle()
    await b.esitle()
    await a.pg.evaluate('t=>window.onImport(t)', yedek)
    await a.js("EYLEM['onay-evet']()")
    await a.bekle(600)
    for _ in range(2):
        await b.esitle()
        await a.esitle()
    esit(await a.js("DB.konaklamalar.length"), await b.js("DB.konaklamalar.length"), 'konaklama sayısı')
