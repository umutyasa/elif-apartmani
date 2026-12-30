"""Hesap, giriş yolları ve eşitleme denemeleri. Her biri tek bir kuralı denetler."""
import json, random, time
from sunucu import ESKI, YENI, Sunucu, Telefon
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
        k.setdefault('bas', time.time())
        srv = Sunucu(bas=k['bas'])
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


async def tikla_sayfa(t, act):
    await t.js("EYLEM['%s']({dataset:{}})" % act)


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
    await t.js("S.tab='ayarlar';ciz();ayarSayfasi('aidat')")
    await yaz(t, ad_kis='1.600', ad_duz=True)
    await tikla(t, 'aidat-kaydet', '#sheet-body')
    m = (await t.js("document.getElementById('sheet-body').innerText")).replace('\xa0', ' ')
    # 5 daire × (Ocak, Şubat, Mart, Nisan, Ekim, Kasım) ödenmişti; Aralık zaten borçluydu
    assert '30 ay' in m and '9.000 ₺' in m, m[-300:]
    esit(await t.js("DB.ayarlar.aidat.kis"), 1300, 'onaydan önce')
    await t.js("EYLEM['at-hepsi']({dataset:{v:''}})")
    await tikla(t, 'at-uygula', '#sheet-body')
    esit(await t.js("[DB.ayarlar.aidat.kis,aidatEksikleri().length,DB.odemeler.filter(o=>o.tutar===1300).length]"), [1600, 30, 30], 'işaretsiz: ödemeler aynı, fark borç')
    await tikla(t, 'aidat-kaydet', '#sheet-body')
    esit(await uyari(t), '', 'değişiklik yokken uyarı')


@deneme('Yedek yükleme uyarısı silinecek kayıtları ve öbür telefonları söylüyor')
async def _(o):
    srv, a, b = await o.ikili()
    yedek = await a.js("JSON.stringify(temizVeri())")
    await a.js("EYLEM['hizli-odendi']({dataset:{id:'d02'}});DB.konaklamalar.push({id:'k9',daire:'2',giris:'2026-12-19',ucret:1500});1")
    await a.pg.evaluate('t=>window.onImport(t)', yedek)
    await a.js("EYLEM['yedek-tam']()")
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


# ---------- Para hesabı ve kiracı dönemi ----------
@deneme('Aidat seçilen aydan değişiyor, önceki aylar eski tutarda kalıyor (Y6)')
async def _(o):
    t = await o.tel()
    await t.js("S.tab='ayarlar';ciz();ayarSayfasi('aidat')")
    await yaz(t, ad_kis='1.600', ad_yaz='400', ad_ay='2027-01')
    await tikla(t, 'aidat-kaydet', '#sheet-body')
    esit(await uyari(t), '', 'geçmişi etkilemeyen değişiklikte uyarı')
    esit(await t.js("['2026-07','2026-12','2027-01','2027-06'].map(a=>aidatTutar(daireBul('d01'),a))"), [300, 1300, 1600, 400], 'aylara göre aidat')
    await yaz(t, ad_kis='1.700', ad_ay='2026-11')
    await tikla(t, 'aidat-kaydet', '#sheet-body')
    esit(await t.js("YIGIN[YIGIN.length-1].tamam.l.map(x=>x.ym+x.kalan).join()"), ','.join(['2026-11400'] * 5), 'ödenmiş Kasım listesi')
    await t.js("EYLEM['at-hepsi']({dataset:{v:''}})")
    await tikla(t, 'at-uygula', '#sheet-body')
    esit(await t.js("['2026-10','2026-11','2027-01'].map(a=>aidatTutar(daireBul('d01'),a))"), [1300, 1700, 1700], 'daha erken aydan başlatınca')
    await yaz(t, ad_kis='1.800', ad_duz=True)
    await tikla(t, 'aidat-kaydet', '#sheet-body')
    if await uyari(t):
        await yine(t, 'aidat-kaydet', '#sheet-body')
    esit(await t.js("['2026-10','2026-11'].map(a=>aidatTutar(daireBul('d01'),a))"), [1300, 1800], 'düzeltme yalnız son dönemi düzeltir')


@deneme('Ay ortası çıkışta gün hesabı, depozito ve kömür kaydı; çıkış geri alınınca her şey aynı')
async def _(o):
    v = ornek()
    v['komur'] = [dict(sezon='2026-2027', tonFiyati=10000, petekKg=600, yuvarla=0, sonOdeme='', toplamTon=0, daireler={})]
    v['daireler'][0]['kiraArtislari'] = [dict(ay='2026-06', eski=9000, yeni=10000)]
    t = await o.tel(v)
    once = await t.js("JSON.stringify(daireBul('d01'))")
    await t.js("daireSayfasi('d01');kiraciCikisSayfasi('d01')")
    metin = await t.js("document.getElementById('c-ozet').innerText")
    assert '18.000' in metin and '10.000' in metin, metin
    await yaz(t, c_tarih='2026-12-10')
    await t.js("document.querySelector('#c-gun button').click()")
    esit(await t.js("document.getElementById('c-kira').value"), '3226', '10 günlük kira')
    await yaz(t, c_iade='4.000', c_kesinti='boya')
    await tikla(t, 'cikis-kaydet', '#sheet-body')
    esit(await t.js("(d=>[d.bos,kiraDurum(d,'2026-12').kira.beklenen,kiraDurum(d,'2026-11').kalan,d.eskiKiracilar[0].komurKalan[0].kalan,depozitoMetni(d.eskiKiracilar[0]),bosBaslangic(d)])(daireBul('d01'))"),
         [True, 3226, 0, 18000, 'Depozito iadesi 4.000 ₺, kesinti 6.000 ₺ (boya)', '2026-12-11'], 'çıkıştan sonra')
    await tikla(t, 'cikis-geri', '#sheet-body')
    await t.js("EYLEM['onay-evet']()")
    sonra = json.loads(await t.js("JSON.stringify(daireBul('d01'))"))
    fark = {k: (json.loads(once).get(k), sonra.get(k)) for k in sonra if json.loads(once).get(k, '') != sonra[k] and sonra[k] not in ('', [], {}, False)}
    esit(fark, {}, 'geri alınan çıkış')
    esit(await t.js("kiraDurum(daireBul('d01'),'2026-12').kira.beklenen"), 10000, 'aralık kirası')


@deneme('Yeni kiracının ilk ayı gün hesabıyla yazılabiliyor')
async def _(o):
    v = ornek()
    v['daireler'][0].update(bos=True, kiraci='', girisTarihi='', baslangic='', eskiKiracilar=[dict(ad='Eski', giris='2026-01', cikis='2026-11')])
    t = await o.tel(v)
    await t.js("daireFormu('d01',true)")
    await yaz(t, d_kiraci='Yeni', d_kira='12.000', d_bas='2026-12-21')
    await t.js("document.querySelector('#ilk-gun button').click()")
    await tikla(t, 'daire-kaydet', '#sheet-body')
    esit(await t.js("['2026-11','2026-12','2027-01'].map(a=>kiraTekDurum(daireBul('d01'),a).beklenen)"), [10000, 4258, 12000], 'aylara göre kira')


@deneme('Çıkan kiracının borcu yeni kiracıya yazılmıyor, dökümler ayrı (K4, Y8, E1)')
async def _(o):
    v = ornek(5, 10)
    v['daireler'][0].update(kiraci='Yeni Kişi', girisTarihi='2026-12-01', baslangic='2026-12', eskiKiracilar=[dict(ad='Eski Kişi', telefon='05000000008', giris='2026-01', cikis='2026-11', depozito=9000, depozitoDurum='alindi', depozitoIade=None)])
    v['odemeler'] += [odeme('y1', 'd01', 'kira', '2026-12', 10000, '2026-12-15'), odeme('ko', 'd01', 'komur', '2026-2027', 700, '2026-10-20'), odeme('ky', 'd01', 'komur', '2026-2027', 800, '2026-12-15')]
    t = await o.tel(v)
    esit(await t.js("[kiraciBorclari(daireBul('d01')).length,borcKalemleri(daireBul('d01')).filter(x=>/Kasım/.test(x.metin)).length,eskiKiraciBorcu(daireBul('d01'),daireBul('d01').eskiKiracilar[0])]"), [1, 0, 11300], 'borçlar')
    esit(await t.js("[dokumVerisi(daireBul('d01')),dokumVerisi(daireBul('d01'),'2026-01|2026-11')].map(v=>[v.ad,v.top.kira,v.top.komur,v.borc])"), [['Yeni Kişi', 10000, 800, 1300], ['Eski Kişi', 100000, 700, 11300]], 'dökümler')
    assert 'Eski Kişi, çıktı' in await t.js("JSON.stringify(hatirlatmaListesi().filter(x=>x.tur==='kira-gec'))"), 'gecikme bildiriminde eski kiracının adı yok'


@deneme('Fazla ödeme görünüyor ve onayla sonraki açık aya geçiyor (O5, G2)')
async def _(o):
    v = ornek()
    v['odemeler'] += [odeme('f1', 'd01', 'kira', '2026-11', 4000, '2026-11-20'), odeme('yok', 'silinmis', 'kira', '2026-11', 5, '2026-11-20'), odeme('c1', 'd02', 'kira', '2026-10', 10000, '2026-10-20')]
    v['odemeler'] = [x for x in v['odemeler'] if x['id'] != 'od0305k']
    v['daireler'][3]['tc'] = '1'
    t = await o.tel(v)
    top = await t.js("DB.odemeler.reduce((a,x)=>a+x.tutar,0)")
    await t.js("kontrolSayfasi()")
    esit(await t.js("kayitKontrol().map(g=>g.b+' '+g.l.length)"), ['İki kez girilmiş olabilir 1', 'Fazla ödeme 2', 'Arada açık kalan aylar 1', 'Dairesi silinmiş 1'], 'bulunanlar')
    await t.js("document.querySelector('[data-act=fazla-tasi][data-id=d01]').click();EYLEM['onay-evet']()")
    esit(await t.js("[fazlaOdemeler(daireBul('d01')).length,kiraDurum(daireBul('d01'),'2026-12').kira.kalan,DB.odemeler.reduce((a,x)=>a+x.tutar,0)]"), [0, 6000, top], 'taşınınca')
    await t.js("document.querySelector('[data-act=kimlik-sil]').click();EYLEM['onay-evet']()")
    esit(await t.js("kimlikKalanlar().length"), 0, 'kimlik bilgisi')
    t2 = await o.tel(ornek())
    esit(await t2.js("kayitKontrol().length"), 0, 'temiz kayıtta bulgu')


@deneme('Kira artışı: yapılmayan listede kalıyor, yanlış artış siliniyor, yasal sınır aşılmıyor (Y12, N23, O16)')
async def _(o):
    v = ornek()
    v['ayarlar']['tufe'] = 33.33
    v['daireler'][0].update(girisTarihi='2024-08-15', baslangic='2024-08', takipBas='2026-01')
    v['daireler'][1].update(girisTarihi='2025-01-15', baslangic='2025-01', takipBas='2026-01', kira=10020)
    t = await o.tel(v)
    esit(await t.js("[sonrakiArtis(daireBul('d01')),oneriKira(daireBul('d02'))]"), ['2026-08-15', 13350], 'geçmiş artış ve öneri')
    assert 10020 * 1.3333 >= 13350
    await t.js("artisSayfasi('d01');document.querySelector('[data-act=artis-yok]').click()")
    esit(await t.js("sonrakiArtis(daireBul('d01'))"), '2027-08-15', 'bu yıl yok denince')
    await t.js("toastGeriAl()")
    esit(await t.js("sonrakiArtis(daireBul('d01'))"), '2026-08-15', 'geri alınca')
    await t.js("kiraDegistir(daireBul('d01'),13000,'2026-12');kaydet();daireSayfasi('d01');document.querySelector('[data-act=artis-sil]').click();EYLEM['onay-evet']()")
    esit(await t.js("[daireBul('d01').kira,daireBul('d01').kiraArtislari.length]"), [10000, 0], 'silinen artış')


@deneme('Günlük ödemeleri tek tek yazılıyor, silinince tutar düşüyor (O6); ödeme şekli kendiliğinden seçilmiyor (Y13)')
async def _(o):
    v = ornek()
    v['konaklamalar'] = [konaklama('k1', '2026-12-10', alinan=1000)]
    t = await o.tel(v)
    await t.js("EYLEM['kon-odeme']({dataset:{k:'k1'}})")
    await yaz(t, ko_tutar='2.000')
    await t.js("document.querySelector('#ko-sekil [data-v=Banka]').click()")
    await tikla(t, 'kon-odeme-kaydet', '#sheet-body')
    esit(await t.js("(k=>[k.alinan,k.odemeler.map(o=>o.tutar+o.sekil).join()])(DB.konaklamalar[0])"), [3000, '2000Banka'], 'ödeme')
    await t.js("EYLEM['kon-odeme']({dataset:{k:'k1'}});document.querySelector('[data-act=kon-odeme-sil]').click();EYLEM['onay-evet']()")
    esit(await t.js("(k=>[k.alinan,k.odemeler.length])(DB.konaklamalar[0])"), [1000, 0], 'silinince')
    await t.js("YIGIN=[];EYLEM['hizli-odendi']({dataset:{id:'d01'}})")
    esit(await t.js("DB.odemeler[DB.odemeler.length-1].sekil"), '', 'hızlı kayıtta ödeme şekli')


# ---------- Kullanım ----------
@deneme('Yarım kalan form geri geliyor, kaydedince ve temizleyince gidiyor (O1)')
async def _(o):
    t = await o.tel()
    await t.js("odemeFormu({daireId:'d01'})")
    await yaz(t, o_tutar='1.234', o_not='yarım')
    await t.js("document.querySelector('#o-tur [data-v=diger]').click();document.querySelector('#o-sekil [data-v=Banka]').click()")
    await yaz(t, o_tutar='1.234')
    await tikla(t, 'sheet-geri', '#sheet')
    await t.git(YENI)
    await t.js("odemeFormu({daireId:'d02'})")
    esit(await t.js("[document.getElementById('o-not').value,!!document.querySelector('.taslak-bar')]"), ['', False], 'başka dairenin formu')
    await t.js("YIGIN=[];sayfaCiz();odemeFormu({daireId:'d01'})")
    esit(await t.js("[document.getElementById('o-tutar').value,document.getElementById('o-not').value,FORM.tur,FORM.sekil,!!document.querySelector('.taslak-bar')]"), ['1.234', 'yarım', 'diger', 'Banka', True], 'geri gelen')
    await tikla(t, 'taslak-sil', '#sheet-body')
    esit(await t.js("document.getElementById('o-not').value"), '', 'temizlenen')
    await yaz(t, o_not='kayıt', o_tutar='500')
    await tikla(t, 'odeme-kaydet', '#sheet-body')
    if await uyari(t):
        await yine(t, 'odeme-kaydet')
    await t.js("odemeFormu({daireId:'d01'})")
    esit(await t.js("!!document.querySelector('.taslak-bar')"), False, 'kaydedilen formun taslağı')
    await tikla(t, 'sheet-geri', '#sheet')
    esit(await t.js("Object.keys(taslaklar()).length"), 0, 'dokunulmayan formda taslak')


@deneme('Sözleşme önizlemesinden dönünce yazılanlar, daire sayfasında kaydırma yeri duruyor (O2, D5)')
async def _(o):
    t = await o.tel()
    await t.js("daireSayfasi('d01');document.getElementById('sheet-body').scrollTop=300;sozlesmeSayfasi('d01')")
    await yaz(t, sz_demirbas='Kombi, ocak', sz_kira='15.000')
    await tikla(t, 'sozlesme-onizle', '#sheet-body')
    await tikla(t, 'sheet-geri', '#sheet')
    esit(await t.js("['sz-demirbas','sz-kira'].map(i=>document.getElementById(i).value)"), ['Kombi, ocak', '15.000'], 'yazılanlar')
    await tikla(t, 'sheet-geri', '#sheet')
    esit(await t.js("document.getElementById('sheet-body').scrollTop"), 300, 'kaydırma yeri')


@deneme('Geçmiş parça parça açılıyor, aya göre süzülüyor; dosyalarda ondalık virgül (N10, D8)')
async def _(o):
    v = ornek(12, 11)
    v['odemeler'][0]['tutar'] = 10000.5
    v['giderler'] = [dict(id='g', kat='su', tutar=12.5, tarih='2026-11-01', aciklama='a;b')]
    v['konaklamalar'] = [konaklama('k1', '2026-12-10', '2026-12-12', '2026-12-12', alinan=1000)]
    t = await o.tel(v)
    await t.js("S.tab='gecmis';ciz()")
    esit(await t.js("document.querySelectorAll('#main .od-row').length"), 100, 'ilk açılış')
    await tikla(t, 'g-daha', '#main')
    esit(await t.js("document.querySelectorAll('#main .od-row').length"), 200, 'devamı')
    await t.js("DEGISIM['g-ay']({value:'2026-03'})")
    esit(await t.js("document.querySelectorAll('#main .od-row').length"), 24, 'mart ödemeleri')
    await t.js("S.raporYil=2026;raporCsv()")
    assert '110000,5;' in await t.js("__dosya.c"), 'gelir dosyası'
    await t.js("giderCsv()")
    assert ';12,5;"a;b";' in await t.js("__dosya.c"), 'gider dosyası'
    await t.js("gunlukCsv('2026')")
    assert ';2;1500;3000;1000;2000;' in await t.js("__dosya.c"), 'Günlük dosyası'


@deneme('Öğreticideki her adım yerini buluyor, sürüm notu bir kez çıkıyor (N12, G3)')
async def _(o):
    from veri import apartman
    t = await o.tel(apartman())
    esit(await t.js("""(()=>{var h=[];TURLAR.forEach((u,i)=>{EYLEM['tur-basla']({dataset:{v:i}});u.adim.forEach((a,n)=>{TURD={tur:u,i:n};turGoster();var e=document.querySelector(a.h);
      if((!e||!e.getClientRects().length)&&!a.yoksa&&!a.ornekToast&&a.h!=='#toast')h.push(u.ad+': '+a.b)});turBitir()});return h})()"""), [], 'yeri bulunamayan adımlar')
    await t.js("S.tab='ozet';ciz()")
    await tikla(t, 'not-tamam', '#main')
    await t.git(YENI)
    esit(await t.js("!!document.querySelector('[data-act=not-tamam]')"), False, 'ikinci açılışta not')


@deneme('Yanlış girilen kış aidatı: seçilen aydan düzeliyor, ödenmiş aylar tamamlanıyor, işaretsiz ve özel aidatlı daireye dokunulmuyor')
async def _(o):
    v = ornek(5, 12)
    v['daireler'][3]['aidatKis'] = 1000
    for x in v['odemeler']:
        if x['daireId'] == 'd04' and x['tur'] == 'aidat' and x['tutar'] == 1300:
            x['tutar'] = 1000
    srv, a, b = await o.ikili(v)
    await a.js("window.aylar=(id)=>DB.odemeler.filter(o=>o.daireId===id&&o.tur==='aidat').sort((x,y)=>x.donem<y.donem?-1:1).map(o=>o.tutar).join()")
    ilk = await a.js("['d01','d02','d04'].map(aylar)")
    await a.js("S.tab='ayarlar';ciz();ayarSayfasi('aidat')")
    await yaz(a, ad_kis='1.600', ad_ay='2026-10')
    await tikla(a, 'aidat-kaydet', '#sheet-body')
    esit(await a.js("YIGIN[YIGIN.length-1].tamam.l.length"), 12, '4 daire × Ekim, Kasım, Aralık')
    await a.js("EYLEM['at-sec']({dataset:{v:'d02|2026-11'}})")
    await tikla(a, 'at-uygula', '#sheet-body')
    son = await a.js("['d01','d02','d04'].map(aylar)")
    esit(son, ['1300,1300,1300,1300,300,300,300,300,300,1600,1600,1600', '1300,1300,1300,1300,300,300,300,300,300,1600,1300,1600', ilk[2]], 'ödemeler')
    esit(await a.js("aidatEksikleri().map(x=>x.k+x.kalan)"), ['d02|2026-11300'], 'borç kalan')
    await a.esitle()
    await b.esitle()
    esit(await b.js("[DB.ayarlar.aidat.kis,aidatEksikleri().length,DB.odemeler.reduce((t,o)=>t+(o.tur==='aidat'?o.tutar:0),0)]"), await a.js("[1600,1,DB.odemeler.reduce((t,o)=>t+(o.tur==='aidat'?o.tutar:0),0)]"), 'öbür telefon')
    await a.js("document.querySelector('#toast button').click()")
    esit(await a.js("['d01','d02','d04'].map(aylar)"), ilk, 'geri alınınca ödemeler')
    esit(await a.js("[DB.ayarlar.aidat.kis,aidatEksikleri().length]"), [1300, 0], 'geri alınınca aidat')


@deneme('Ayın toplamı Özet’te kaydırmadan görünüyor, geciken hemen altında (O3)')
async def _(o):
    from veri import apartman
    t = await o.tel(apartman())
    await t.js("S.tab='ozet';ciz()")
    r = await t.js("(()=>{var k=[...document.querySelectorAll('#main .card')],i=k.findIndex(e=>e.matches('.ay-toplam')),b=document.querySelector('.ay-toplam .counts').getBoundingClientRect();return [i,b.bottom<document.getElementById('tabs').getBoundingClientRect().top,k.findIndex(e=>/geciken/i.test(e.innerText))<k.findIndex(e=>e.querySelector('.takvim')||e.matches('.takvim'))]})()")
    esit(r, [1, True, True], 'sıra ve görünürlük')


@deneme('Ayarlar gruplu: her satır açılıyor, değişiklik sayfayı kapatmadan görünüyor, + düğmesi kaydırırken çekiliyor (N18, N19, D2)')
async def _(o):
    from veri import apartman
    srv, t, b = await o.ikili(apartman())
    await t.js("S.tab='ayarlar';ciz()")
    n = await t.js("document.querySelectorAll('#main .ay-sat').length")
    assert n >= 11, n
    for i in range(n):
        await t.js("YIGIN=[];sayfaCiz();S.tab='ayarlar';ciz();document.querySelectorAll('#main .ay-sat')[%d].click()" % i)
        esit(await t.js("[document.getElementById('sheet').hidden,document.getElementById('sheet-body').innerText.length>40]"), [False, True], 'satır %d' % i)
    for act in ('oto-klasor', 'drive-yedekle', 'yedek-al', 'yedek-parola', 'yedek-liste', 'hk-liste', 'drive-yukle', 'yedek-yukle', 'metin-ac', 'csv'):
        await t.js("YIGIN=[];sayfaCiz();ayarSayfasi('yedek')")
        esit(await t.js("!!document.querySelector('#sheet-body [data-act=%s]')" % act), True, act)
    await t.js("YIGIN=[];sayfaCiz();ayarSayfasi('hatirlatma');document.querySelector('#sheet-body [data-act=hatirlat-gun][data-v=\"7\"]').click()")
    esit(await t.js("[YIGIN.length,document.querySelector('#sheet-body [data-act=hatirlat-gun][data-v=\"7\"]').classList.contains('on')]"), [1, True], 'hatırlatma günü')
    await t.js("var e=document.getElementById('a-saat');e.value='9';e.dispatchEvent(new Event('change',{bubbles:true}))")
    await tikla(t, 'sheet-geri', '#sheet')
    assert '09:00' in await t.js("document.getElementById('main').innerText"), 'listedeki saat'
    await t.js("S.tab='daireler';ciz();window.scrollTo(0,600)")
    await t.bekle(350)
    esit(await t.js("getComputedStyle(document.getElementById('fab')).opacity"), '0', 'aşağı kaydırınca')
    await t.js("window.scrollTo(0,500)")
    await t.bekle(350)
    esit(await t.js("getComputedStyle(document.getElementById('fab')).opacity"), '1', 'yukarı kaydırınca')


# ---------- Yedek ve geri getirme ----------
@deneme('Silinen her kayıt türü geri geliyor, toplamlar ilk haline dönüyor, öbür telefonda da (O7)')
async def _(o):
    v = ornek()
    v['konaklamalar'] = [konaklama('k1', '2026-12-10', '2026-12-12', '2026-12-12', alinan=1000)]
    v['giderler'] = [dict(id='g1', kat='su', tutar=250, tarih='2026-12-01', aciklama='su')]
    v['notlar'] = [dict(id='n1', daireId='d02', metin='musluk', durum='bekliyor', tarih='2026-12-01')]
    v['daireler'][2]['teslimler'] = [dict(id='t1', tur='giris', tarih='2026-01-05', kontrol={}, fotolar=[])]
    srv, a, b = await o.ikili(v)
    say = "[DB.daireler.length,DB.odemeler.length,DB.notlar.length,DB.giderler.length,DB.konaklamalar.length,teslimler(),toplam()]"
    for t in (a, b):
        await t.js("window.teslimler=()=>DB.daireler.reduce((x,d)=>x+(d.teslimler||[]).length,0);window.toplam=()=>DB.odemeler.reduce((x,o)=>x+o.tutar,0)+DB.giderler.reduce((x,o)=>x+o.tutar,0)+DB.konaklamalar.reduce((x,k)=>x+konKazanc(k,'2026'),0)")
    ilk = await a.js(say)
    for ac_, act, veri in (("giderFormu('g1')", 'gider-sil', ''), ("konFormu('k1')", 'kon-sil', ''), ("isFormu('n1')", 'is-sil', ''), ("daireSayfasi('d03');teslimFormu('d03','giris','t1')", 'teslim-sil', ''), ("daireFormu('d02')", 'daire-sil', '')):
        await a.js(ac_)
        await tikla(a, act, '#sheet-body')
        await a.js("EYLEM['onay-evet']();YIGIN=[];sayfaCiz()")
    son = await a.js(say)
    assert son[0] == ilk[0] - 1 and son[1] < ilk[1] and son[2:6] == [0, 0, 0, 0], son
    await a.esitle()
    await b.esitle()
    esit(await b.js(say), son, 'öbür telefonda silinmiş hali')
    await b.js("silinenlerSayfasi()")
    esit(await b.js("document.querySelectorAll('#sheet-body [data-act=geri-getir]').length"), 5, 'listede (dairenin ödemeleri ayrıca yazılmaz)')
    await b.js("['daire','teslim','is','konaklama','gider'].forEach(t=>geriGetir(DB.silinenler.filter(s=>s.tur===t)[0].id))")
    esit(await b.js(say), ilk, 'geri gelen')
    await b.esitle()
    await a.esitle()
    esit(await a.js(say), ilk, 'öbür telefonda geri gelen')
    esit(await a.js("DB.silinenler.length"), 0, 'kalan silinen')


@deneme('Yedekten yalnız eksikler ekleniyor, şimdiki kayıt ve bilerek silinen dokunulmuyor (Y4)')
async def _(o):
    srv, a, b = await o.ikili()
    yedek = json.loads(await a.js("JSON.stringify(temizVeri())"))
    yedek['odemeler'].append(dict(yedek['odemeler'][0], id='eskikayit', donem='2025-05', tarih='2025-05-15'))
    yedek['daireler'][0]['kira'] = 1
    await a.js("odemeleriSil(o=>o.id===DB.odemeler[3].id);kaydet()")
    await b.js("EYLEM['hizli-odendi']({dataset:{id:'d02'}})")
    await b.esitle()
    n = await a.js("DB.odemeler.length")
    await a.pg.evaluate('t=>window.onImport(t)', json.dumps(yedek))
    await tikla(a, 'yedek-ekle', '#sheet-body')
    await a.esitle()
    await b.esitle()
    for t in (a, b):
        esit(await t.js("[DB.odemeler.length,daireBul('d01').kira===1,DB.odemeler.some(o=>o.id==='eskikayit')]"), [n + 3, False, True], t.ad)


@deneme('Yedekteki bozuk kimlik sayfaya kod olarak girmiyor (D10)')
async def _(o):
    t = await o.tel()
    y = ornek()
    y['daireler'][0]['id'] = '"><img src=x onerror=window.__c=1>'
    for x in y['odemeler']:
        if x['daireId'] == 'd01':
            x['daireId'] = y['daireler'][0]['id']
    await t.pg.evaluate('t=>window.onImport(t)', json.dumps(y))
    await t.js("EYLEM['yedek-tam']();EYLEM['onay-evet']();S.tab='daireler';ciz()")
    await t.bekle(200)
    esit(await t.js("[!!window.__c,DB.daireler.every(d=>/^[\\w-]+$/.test(d.id)),DB.odemeler.every(o=>!!daireBul(o.daireId))]"), [False, True, True], 'kimlikler')


@deneme('Parolalı yedek yalnız doğru parolayla açılıyor (O19)')
async def _(o):
    t = await o.tel()
    await tikla_sayfa(t, 'yedek-parola')
    await yaz(t, py_1='gizli12', py_2='gizli12')
    await tikla(t, 'parola-yedek', '#sheet-body')
    await t.kadar("window.__dosya")
    d = await t.js("__dosya.c")
    assert 'Kira' not in d and 'daireler' not in d and 'elifYedek' in d, d[:100]
    await t.pg.evaluate('t=>window.onImport(t)', d)
    await yaz(t, py_1='yanlış')
    await tikla(t, 'parola-ac', '#sheet-body')
    await t.bekle(900)
    esit(await t.js("document.getElementById('sheet-title').innerText"), 'Parolalı yedek', 'yanlış parola')
    await yaz(t, py_1='gizli12')
    await tikla(t, 'parola-ac', '#sheet-body')
    await t.kadar("document.getElementById('sheet-title').innerText==='Yedeği yükle'")


@deneme('Değişiklik geçmişi kimin neyi değiştirdiğini gösteriyor (O8)')
async def _(o):
    srv, a, b = await o.ikili()
    await b.js("daireBul('d01').telefon='0555';kiraDegistir(daireBul('d01'),13000,'2026-12');DB.giderler.push(degDamga({id:'g5',kat:'su',tutar:99,tarih:'2026-12-02'}));DB.ayarlar.saat=9;kaydet()")
    await b.esitle()
    await b.js("odemeleriSil(o=>o.id===DB.odemeler[0].id);kaydet()")
    await b.esitle()
    await a.js("gecmisSayfasi()")
    await a.kadar("/13.000/.test(document.getElementById('sheet-body').innerText)")
    m = (await a.js("document.getElementById('sheet-body').innerText")).replace('\xa0', ' ')
    for x in ('Kira: 10.000 ₺ → 13.000 ₺', 'Gider · 99 ₺', 'Bildirim saati: 10 → 9', 'Kayıt silindi', 'Kayıt eklendi'):
        assert x in m, (x, m)
    await a.js("DEGISIM['dg-daire']({value:'d02'})")
    assert 'Kira:' not in await a.js("document.getElementById('sheet-body').innerText"), 'daire seçimi'


@deneme('Haftalık kopya bir kez alınıyor ve geri açılıyor, eskisi siliniyor (N26)')
async def _(o):
    v = ornek()
    for i in (0, 1):
        v['daireler'][i]['kiraciNot'] = 'emoji 🙂 “tırnak” ' + 'ş' * 350000
    srv, a, b = await o.ikili(v)
    srv.kol.setdefault('yedek', {})['2026-09-24-0'] = dict(json='x', silindi=False, kim='a@x', zaman='2026-09-24T00:00:00Z', ut='2026-09-24T00:00:00Z', surum=1, gizli=False)
    for t in (a, b):
        await t.js("delete DB._hafta")
        await t.esitle()
        await t.bekle(150)
    esit(sorted(srv.kol['yedek']), ['2026-12-17-0', '2026-12-17-1', '2026-12-17-2'], 'kopya parçaları')
    esit({d['kim'] for d in srv.kol['yedek'].values()}, {'a@x'}, 'kopyayı alan')
    await b.js("haftalikSayfasi()")
    await b.pg.wait_for_selector('#sheet-body [data-act=hk-ac]')
    await tikla(b, 'hk-ac', '#sheet-body')
    await b.pg.wait_for_selector('#sheet-body [data-act=yedek-tam]')
    esit(await b.js("YIGIN[YIGIN.length-1].yedek.daireler[0].kiraciNot===daireBul('d01').kiraciNot"), True, 'metin')


@deneme('Eksik alanlı kayıtlarla bütün sayfalar açılıyor (O14)')
async def _(o):
    from ekran import SAYFALAR, SEKMELER
    from veri import apartman
    R = random.Random(5)
    for tur in range(3):
        v = apartman()
        for kol in ('daireler', 'odemeler', 'notlar', 'giderler', 'konaklamalar'):
            for x in v[kol]:
                k = R.choice([k for k in x if k not in ('id', 'no')])
                if R.random() < .5:
                    x.pop(k)
                else:
                    x[k] = None
        t = await o.tel(v)
        await t.js("window.id='d02';window.bos='d04'")
        for s in SEKMELER:
            await t.js("YIGIN=[];sayfaCiz();S.tab='%s';ciz()" % s)
        for _, k in SAYFALAR:
            await t.js("YIGIN=[];sayfaCiz();(()=>{%s})()" % k)
        await t.bekle(50)


@deneme('Çık ve sil bu telefonu boşaltıyor, ortak kayıt duruyor (O19)')
async def _(o):
    srv, a, b = await o.ikili()
    n = len(srv.canli('odemeler'))
    await a.js("EYLEM['senk-sil']();EYLEM['onay-evet']()")
    await a.bekle(1800)
    esit(await a.js("[DB.daireler.length,DB.odemeler.length,!!DB._oturum]"), [0, 0, False], 'bu telefon')
    esit([len(srv.canli('odemeler')), await b.js("DB.odemeler.length")], [n, n], 'ortak kayıt')
    esit(await a.giris('a@x'), 'cekildi', 'yeniden giriş')
    esit(await a.js("DB.odemeler.length"), n, 'yeniden gelen')


# ---------- Telefon tarafıyla birlikte ----------
@deneme('Giriş anahtarı kayıtlardan ayrı dosyada, açılışta ve eski sürüme dönünce oturum açık kalıyor (O19)')
async def _(o):
    srv, a, b = await o.ikili()
    ayri = "[localStorage.__data.includes('refreshToken'),(localStorage.__oturum||'').includes('refreshToken'),!!DB._oturum]"
    esit(await a.js(ayri), [False, True, True], 'girişten sonra')
    await a.git(YENI)
    esit(await a.js(ayri), [False, True, True], 'yeniden açınca')
    esit(await a.esitle(), 'tamam', 'eşitleme')
    # Önceki sürümden gelen kayıt dosyası: anahtar içinde
    await a.js("localStorage.__data=JSON.stringify(DB);localStorage.removeItem('__oturum')")
    await a.git(YENI)
    esit(await a.js(ayri), [False, True, True], 'önceki sürümden geçiş')
    if ESKI:
        await a.git(ESKI)
        esit(await a.js("!!DB._oturum"), True, 'eski sürümde oturum')
    await a.git(YENI)
    await a.js("cikisYap()")
    esit(await a.js(ayri), [False, False, False], 'çıkıştan sonra')


@deneme('Yer dolunca ve dosya bozulunca kullanıcı haber alıyor (N6, O13)')
async def _(o):
    t = await o.tel()
    await t.js("window.__yerYok=1;kaydet()")
    assert 'boş yer kalmadı' in await t.js("document.getElementById('toast').innerText")
    await t.js("window.__yerYok=0;window.__kurtar='onceki';acilisHaberi()")
    esit(await t.js("document.getElementById('sheet-title').innerText"), 'Kayıtlar kurtarıldı', 'bilgi')


@deneme('Ekransız eşitleme öbür telefonun kaydını alıp bildirimi yeniliyor (Y5)')
async def _(o):
    srv, a, b = await o.ikili()
    await b.js("EYLEM['hizli-odendi']({dataset:{id:'d01'}})")
    await b.esitle()
    await a.pg.add_init_script("window.Android.arkaPlan=()=>true;window.Android.arkaBitti=(t)=>{window.__arka=[t,!!window.__acildi]}")
    await a.git(YENI)
    await a.kadar("window.__arka")
    esit(await a.js("window.__arka"), [True, False], 'arka plan sonucu')
    esit(await a.js("kiraDurum(daireBul('d01'),'2026-12').kod"), 'odendi', 'alınan ödeme')
    esit(await a.js("JSON.parse(localStorage.__data).odemeler.length===DB.odemeler.length&&JSON.parse(__hat).items.length>0"), True, 'yazılan')


@deneme('Fotoğrafın orta boy kopyası öbür telefona bakınca iniyor, silinince gidiyor (O11)')
async def _(o):
    srv, a, b = await o.ikili()
    await a.js("""(()=>{var c=document.createElement('canvas');c.width=1600;c.height=1200;var x=c.getContext('2d');for(var i=0;i<300;i++){x.fillStyle='hsl('+i*7+',60%,50%)';x.fillRect(i*5,i*3,90,90)}
      BR.fotoKaydet('f1.jpg',c.toDataURL('image/jpeg',.82).split(',')[1]);DB.notlar.push({id:'n1',daireId:'d02',metin:'musluk',durum:'bekliyor',tarih:'2026-12-01',fotolar:[{ad:'f1.jpg',k:'',t:'2026-12-01'}]});kaydet()})()""")
    await a.esitle()
    await a.bekle(400)
    assert 20000 < len(srv.kol['fotolar']['f1.jpg']['json']) < 900000, 'gönderilen boy'
    await b.esitle()
    esit(await b.js("BR.fotoVar('f1.jpg')"), False, 'bakmadan önce')
    await b.js("fotoGoster(DB.notlar[0].fotolar,0,'')")
    await b.kadar("BR.fotoVar('f1.jpg')")
    await b.kadar("!document.getElementById('fp-not')")
    n = srv.istekler
    await b.esitle()
    await b.bekle(200)
    esit(len([1 for d in srv.kol['fotolar'].values() if d['kim'] == 'b@x']), 0, 'inen fotoğraf geri gönderilmez')
    await b.js("fotoYokEt('f1.jpg');DB.notlar[0].fotolar=[];kaydet()")
    await b.esitle()
    await b.bekle(300)
    esit(srv.kol['fotolar'], {}, 'silinen kopya')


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
    await b.git(YENI)
    esit(await b.esitle(), 'tamam', 'geçişten sonraki eşitleme')
    esit([x for x in srv.yazilan[n:] if x[1] != 'telefonlar'], [], 'geçişte yazılan kayıt')
    esit(await b.js("[DB.ayarlar.aidat.kis,DB.konaklamalar.length,DB.odemeler.length,DB.komur.length]"), [1600, 2, 110, 1], 'geçişten sonra kayıtlar')


@deneme('Eski bilgiyle duran telefon ortak ayarları ezmiyor (K1)')
async def _(o):
    srv, a, b = await o.ikili()
    await a.js("DB.ayarlar.aidat.kis=1600;kaydetYerel()")
    await a.esitle()
    await b.js("DB.ayarlar.saat=9;kaydetYerel()")
    await b.esitle()
    esit(srv.belge('genel', 'ayar')['ayarlar']['aidat']['kis'], 1600, 'sunucudaki kış aidatı')


@deneme('Aynı dairede iki telefondan farklı bilgi birleşiyor (K1)')
async def _(o):
    srv, a, b = await o.ikili()
    await a.js("daireBul('d03').telefon='0500 000 33 33';kaydetYerel()")
    await b.js("daireBul('d03').kiraciNot='Kapı kilidi değişti';kaydetYerel()")
    await a.esitle()
    await b.esitle()
    await a.esitle()
    d = srv.belge('daireler', 'd03')
    esit([d['telefon'], d.get('kiraciNot')], ['0500 000 33 33', 'Kapı kilidi değişti'], 'daire')


@deneme('Kaydettikten hemen sonraki ikinci değişiklik kaybolmuyor (K2)')
async def _(o):
    srv, a, b = await o.ikili()
    a.gecikme = 0.6
    await a.js("daireBul('d02').telefon='0500 000 00 01';kaydet()")
    await a.bekle(1500 + 900)
    await a.js("daireBul('d02').petek=9;kaydet()")
    await a.bekle(7000)
    esit(await a.js("daireBul('d02').petek"), 9, 'petek')


@deneme('Giriş yarıda kesilince ortak kayıt bozulmuyor (K3)')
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


@deneme('Oturum düşükken girilen ödeme kaybolmuyor (K3)')
async def _(o):
    srv, a, b = await o.ikili()
    b.oturum_bozuk = True
    await b.js("DB._oturum.bitis=0")
    await b.esitle()
    await b.js("EYLEM['hizli-odendi']({dataset:{id:'d04'}})")
    b.oturum_bozuk = False
    await b.giris('b@x')
    esit(await b.js("DB.odemeler.filter(o=>o.daireId==='d04'&&o.donem==='2026-12').length"), 2, 'ödeme')


@deneme('Tek büyük kayıt öbür kayıtların gitmesini engellemiyor (Y3)')
async def _(o):
    srv, a, b = await o.ikili()
    await a.js("daireBul('d05').teslimler=[{id:'t',tur:'giris',tarih:bugun(),fotolar:[{ad:'f',k:'A'.repeat(1100000)}]}];EYLEM['hizli-odendi']({dataset:{id:'d02'}})")
    await a.esitle()
    esit(len([1 for d in srv.kol['odemeler'].values() if not d['silindi'] and json.loads(d['json'])['donem'] == '2026-12']), 2, 'giden ödeme')


@deneme('Silinip yedekten dönen konaklama iki telefonda aynı (N2)')
async def _(o):
    v = ornek()
    v['konaklamalar'] = [konaklama('k0', '2026-12-01', '2026-12-03', '2026-12-03')]
    srv, a, b = await o.ikili(v)
    yedek = await a.js("JSON.stringify(temizVeri())")
    await a.js("DB.konaklamalar=[];DB.konSilinen=['k0'];kaydetYerel()")
    await a.esitle()
    await b.esitle()
    await a.pg.evaluate('t=>window.onImport(t)', yedek)
    await a.js("EYLEM['yedek-tam']();EYLEM['onay-evet']()")
    await a.bekle(600)
    for _ in range(2):
        await b.esitle()
        await a.esitle()
    esit(await a.js("DB.konaklamalar.length"), await b.js("DB.konaklamalar.length"), 'konaklama sayısı')


def yazilan(srv, ad):
    return [x[1:] for x in srv.yazilan if x[0] == ad and x[1] != 'telefonlar']


@deneme('Aynı bilgi iki telefonda değişince son yapılan kalıyor, öbürü sayfada görünüyor')
async def _(o):
    srv, a, b = await o.ikili()
    a.cevrimdisi = True
    await a.js("daireBul('d01').telefon='0500 000 00 01';kaydet()")
    await a.bekle(1900)  # kendiliğinden eşitleme denemesi: değişiklik saati saklanır
    await b.js("daireBul('d01').telefon='0500 000 00 02';kaydet()")
    await b.esitle()
    a.cevrimdisi = False
    await a.esitle()
    await b.esitle()
    esit([await t.js("daireBul('d01').telefon") for t in (a, b)] + [srv.belge('daireler', 'd01')['telefon']], ['0500 000 00 02'] * 3, 'sonra yazılan')
    esit(await a.js("DB._cakisma.map(c=>c.alan+' '+c.giden).join()"), 'telefon 0500 000 00 01', 'yazılmayan değer')
    esit(await a.js("senkHal().kod"), 'dikkat', 'işaret')
    await a.js("senkSayfasi()")
    assert 'Yazılmayan: 0500 000 00 01' in await a.js("document.getElementById('sheet-body').innerText"), 'Ortak kayıt sayfasında yok'
    esit(await a.js("senkHal().kod"), 'tamam', 'görüldükten sonra işaret')
    b.cevrimdisi = True
    await a.js("YIGIN=[];daireBul('d02').telefon='0500 000 00 03';kaydet()")
    await a.esitle()
    await b.bekle(300)
    await b.js("daireBul('d02').telefon='0500 000 00 04';kaydet()")
    b.cevrimdisi = False
    await b.esitle()
    await a.esitle()
    esit([await t.js("daireBul('d02').telefon") for t in (a, b)], ['0500 000 00 04'] * 2, 'internetsizken ama daha sonra yazılan')


@deneme('Günlük’te iki telefondan alınan para toplanıyor, yanıtı kaybolan yazma iki kez sayılmıyor')
async def _(o):
    v = ornek()
    v['konaklamalar'] = [konaklama('k0', '2026-12-10')]
    srv, a, b = await o.ikili(v)
    for t in (a, b):
        await t.js("var k=DB.konaklamalar[0];k.alinan+=500;degDamga(k);kaydet()")
    await a.esitle()
    await b.esitle()
    await a.esitle()
    esit([await t.js("DB.konaklamalar[0].alinan") for t in (a, b)], [1000, 1000], 'iki telefonun toplamı')
    a.yanit_kaybi = 1
    await a.js("var k=DB.konaklamalar[0];k.alinan+=300;degDamga(k);kaydet()")
    await a.esitle()
    await a.js("var k=DB.konaklamalar[0];k.alinan+=200;degDamga(k);kaydet()")
    esit(await a.esitle(), 'tamam', 'ikinci deneme')
    await b.esitle()
    esit([await t.js("DB.konaklamalar[0].alinan") for t in (a, b)], [1500, 1500], 'yanıt kaybından sonra')


@deneme('Yanıtı kaybolan ödeme iki kez yazılmıyor')
async def _(o):
    srv, a, b = await o.ikili()
    a.yanit_kaybi = 1
    await a.js("EYLEM['hizli-odendi']({dataset:{id:'d01'}})")
    esit(await a.esitle(), 'İnternete bağlanılamadı.', 'ilk deneme')
    esit(await a.js("senkHal().kod+' '+SENK.bekleyen"), 'bekliyor 2', 'işaret')
    esit(await a.esitle(), 'tamam', 'ikinci deneme')
    await b.esitle()
    esit(await b.js("DB.odemeler.filter(o=>o.daireId==='d01'&&o.donem==='2026-12').length"), 2, 'öbür telefondaki ödeme')
    esit(await a.js("senkHal().kod"), 'tamam', 'işaret')


@deneme('Sunucuda geç görünen kayıt atlanmıyor (N1)')
async def _(o):
    srv, a, b = await o.ikili()
    srv.gec_gorunen = True
    await a.js("DB.odemeler.push({id:'gec',kayit:'',daireId:'d01',tur:'diger',donem:'',tutar:5,tarih:bugun()});kaydet()")
    await a.esitle()
    srv.gec_gorunen = False
    await a.js("DB.odemeler.push({id:'sonra',kayit:'',daireId:'d01',tur:'diger',donem:'',tutar:6,tarih:bugun()});kaydet()")
    await a.esitle()
    await b.esitle()
    esit(await b.js("DB.odemeler.filter(o=>/^(gec|sonra)$/.test(o.id)).map(o=>o.id).join()"), 'sonra', 'ilk okumada görünen')
    for d in srv.kol['odemeler'].values():
        d['gizli'] = False
    await b.esitle()
    esit(await b.js("DB.odemeler.filter(o=>/^(gec|sonra)$/.test(o.id)).map(o=>o.id).sort().join()"), 'gec,sonra', 'ikinci okumada')
    srv.bas -= 200  # üç dakika sonra aynı kayıtlar yeniden okunmaz
    await b.esitle()
    esit(await b.js("SENK.oturmus.odemeler===DB._son.odemeler"), True, 'okuma sınırı ilerledi')


@deneme('Yanıt gelmeyen istek eşitlemeyi kilitlemiyor, geç yanıt yeni isteğe karışmıyor (N3, N4)')
async def _(o):
    srv, a, b = await o.ikili()
    await a.js("HTTP_SURE=300")
    a.yanitsiz = True
    await a.js("EYLEM['hizli-odendi']({dataset:{id:'d01'}})")
    await a.esitle()
    esit(await a.js("SENK.hataTur"), 'ag', 'süresi dolan istek')
    a.yanitsiz = False
    esit(await a.esitle(), 'tamam', 'sonraki eşitleme')
    ilk = await a.js("HTTP_ON")
    await a.git(YENI)
    assert ilk != await a.js("HTTP_ON"), 'istek kimlikleri açılışta aynı başlıyor'
    await a.js("window.onHttp('h1',200,'[]')")


@deneme('İlk girişte yalnız bu telefonda olan kayıt soruluyor, kaybolmuyor')
async def _(o):
    srv, a, b = await o.ikili()
    v = ornek(5, 11)
    for d in v['daireler']:
        d['id'] = 'x' + d['no']
    v['odemeler'] = [dict(odeme('eski', 'x3', 'kira', '2026-12', 10000, '2026-12-16'), kim=''), dict(odeme('kurulum', 'x3', 'kira', '2026-05', 10000, '2026-05-16'), toplu='ilk-yukleme')]
    v['konaklamalar'] = [konaklama('kx', '2026-12-18', ad='Yeni Misafir')]
    c = await Telefon('C', srv).ac(o.t, v, bas=srv.bas)
    o.acik.append(c)
    await c.js("S.tab='ayarlar';ciz();ayarSayfasi('hesap');document.getElementById('g-email').value='c@x';document.getElementById('g-sifre').value='x';document.querySelector('[data-act=senk-giris]').click()")
    await c.kadar("document.getElementById('senk-govde')")
    esit(await c.js("[DB._ek.n,DB.odemeler.length,DB.konaklamalar.length,DB.daireler.map(d=>d.id).join()]"), [2, 110, 0, 'd01,d02,d03,d04,d05'], 'girişten sonra')
    metin = await c.js("document.getElementById('sheet-body').innerText")
    assert 'Daire 3 · Aralık 2026 kirası' in metin and 'Yeni Misafir' in metin, metin[:300]
    esit(yazilan(srv, 'C'), [], 'sorulmadan gönderilen')
    await tikla(c, 'ek-ekle', '#sheet-body')
    await c.esitle()
    await a.esitle()
    esit(await a.js("[DB.odemeler.filter(o=>o.id==='eski').map(o=>o.daireId).join(),DB.konaklamalar.length,!!DB._ek]"), ['d03', 1, False], 'öbür telefonda')


@deneme('Tabansız ilk giriş yarıda kesilince hiçbir şey gönderilmiyor, sonra tamamlanıyor (K3)')
async def _(o):
    srv, a, b = await o.ikili()
    v = ornek()
    v['daireler'][0]['kira'] = 1
    c = await Telefon('C', srv).ac(o.t, v, bas=srv.bas)
    o.acik.append(c)
    c.kes_sonra = 3
    assert (await c.giris('c@x')).startswith('HATA'), 'giriş kesilmedi'
    await c.js("daireBul('d02').petek=77;kaydet()")
    await c.git(YENI)
    await c.esitle()
    esit(yazilan(srv, 'C'), [], 'kesikken gönderilen')
    c.kes_sonra = None
    esit(await c.esitle(), 'tamam', 'sonraki eşitleme')
    esit(await c.js("[daireBul('d01').kira,daireBul('d02').petek,DB.odemeler.length,!!DB._ilk]"), [10000, 3, 110, False], 'ortak kayıttan alınan')
    esit(yazilan(srv, 'C'), [], 'gönderilen')


@deneme('İlk telefonun aktarımı yarıda kalınca kaldığı yerden sürüyor')
async def _(o):
    srv = Sunucu()
    a = await Telefon('A', srv).ac(o.t, ornek(12, 11), bas=srv.bas)
    o.acik.append(a)
    a.kes_sonra = 7  # giriş, beş bölüm ve ilk 200 kayıt gider, gerisi kesilir
    assert (await a.giris('a@x')).startswith('HATA'), 'aktarım kesilmedi'
    n = len(srv.canli('odemeler'))
    assert 0 < n < 264, 'yarım aktarım bekleniyordu, giden %d' % n
    a.kes_sonra = None
    await a.git(YENI)
    esit(await a.esitle(), 'tamam', 'sonraki eşitleme')
    esit([len(srv.canli('odemeler')), len(srv.canli('daireler')), await a.js("DB.odemeler.length"), await a.js("!!DB._ek")], [264, 12, 264, False], 'tamamlanan aktarım')


@deneme('Yedek yükleme internetsizken yapılırsa sonra tamamlanıyor, öbür telefon da aynı oluyor')
async def _(o):
    v = ornek()
    v['konaklamalar'] = [konaklama('k0', '2026-12-01', '2026-12-03', '2026-12-03')]
    srv, a, b = await o.ikili(v)
    yedek = json.loads(await a.js("JSON.stringify(temizVeri())"))
    yedek['daireler'][0]['kira'] = 12345
    yedek['odemeler'] = yedek['odemeler'][:-3]
    await b.js("EYLEM['hizli-odendi']({dataset:{id:'d01'}});DB.konaklamalar.push(degDamga({id:'k9',daire:'9',giris:'2026-12-19',ucret:1500,cikti:''}));kaydet()")
    await b.esitle()
    a.cevrimdisi = True
    await a.pg.evaluate('t=>window.onImport(t)', json.dumps(yedek))
    await a.js("EYLEM['yedek-tam']();EYLEM['onay-evet']()")
    await a.bekle(300)
    await a.git(YENI)
    a.cevrimdisi = False
    esit(await a.esitle(), 'tamam', 'sonraki eşitleme')
    await b.esitle()
    for t in (a, b):
        esit(await t.js("[daireBul('d01').kira,DB.odemeler.length,DB.konaklamalar.length,!!DB._tam]"), [12345, 107, 1, False], t.ad)


@deneme('Form açıkken başka telefondan gelen değişiklik, form kaydedilince kaybolmuyor')
async def _(o):
    v = ornek()
    v['konaklamalar'] = [konaklama('k0', '2026-12-10')]
    srv, a, b = await o.ikili(v)
    await a.js("daireFormu('d01')")
    await b.js("daireBul('d01').petek=9;daireBul('d01').odemeGunu=20;kaydet()")
    await b.esitle()
    await a.esitle()
    await yaz(a, d_tel='0500 000 77 77', d_gun='7')
    await tikla(a, 'daire-kaydet', '#sheet-body')
    esit(await a.js("(d=>[d.petek,d.telefon,d.odemeGunu])(daireBul('d01'))"), [9, '0500 000 77 77', 7], 'daire formu')
    await a.js("YIGIN=[];sayfaCiz();S.tab='gunluk';ciz();konFormu('k0')")
    await b.js("var k=DB.konaklamalar[0];k.alinan=700;degDamga(k);kaydet()")
    await b.esitle()
    await a.esitle()
    await yaz(a, kn_ad='Yeni Ad')
    await tikla(a, 'kon-kaydet', '#sheet-body')
    await a.esitle()
    await b.esitle()
    for t in (a, b):
        esit(await t.js("(k=>[k.ad,k.alinan])(DB.konaklamalar[0])"), ['Yeni Ad', 700], 'konaklama formu ' + t.ad)
    # Değişiklik geldikten sonra açılan formda kullanıcının eski değere dönmesi sayılır
    await a.js("daireFormu('d01')")
    await yaz(a, d_petek='3')
    await tikla(a, 'daire-kaydet', '#sheet-body')
    esit(await a.js("daireBul('d01').petek"), 3, 'bilerek eski değere dönülmesi')
    # Ayarlar'da yazı yazılırken gelen değişiklik
    await a.js("YIGIN=[];sayfaCiz();S.tab='ayarlar';ciz();ayarSayfasi('aidat');document.getElementById('ad-yaz').focus()")
    await b.js("DB.ayarlar.aidat.kis=1600;kaydet()")
    await b.esitle()
    await a.esitle()
    await yaz(a, ad_yaz='350')
    await tikla(a, 'aidat-kaydet', '#sheet-body')
    if await a.js("!!YIGIN[YIGIN.length-1].tamam"):
        await tikla(a, 'at-uygula', '#sheet-body')
    esit(await a.js("[DB.ayarlar.aidat.yaz,DB.ayarlar.aidat.kis]"), [350, 1600], 'aidat ayarı')


@deneme('Form açıkken silinen kayıt yeniden oluşmuyor')
async def _(o):
    srv, a, b = await o.ikili()
    await a.js("odemeFormu({id:'od0111k'})")
    await b.js("odemeleriSil(o=>o.id==='od0111k');kaydet()")
    await b.esitle()
    await a.esitle()
    await yaz(a, o_tutar='9.999')
    await tikla(a, 'odeme-kaydet', '#sheet-body')
    if await uyari(a):
        await yine(a, 'odeme-kaydet')
    esit(await a.js("[DB.odemeler.some(o=>o.id==='od0111k'||o.tutar===9999),YIGIN.length]"), [False, 0], 'silinen ödeme')


@deneme('Yazı yazarken gelen kayıt kutuyu silmiyor')
async def _(o):
    srv, a, b = await o.ikili()
    await a.js("S.tab='daireler';ciz();var e=document.getElementById('arama');e.focus();e.value='3';e.dispatchEvent(new Event('input',{bubbles:true}))")
    await b.js("daireBul('d03').kiraci='Yeni Ad';kaydet()")
    await b.esitle()
    await a.esitle()
    esit(await a.js("[document.activeElement.id,document.getElementById('arama').value,daireBul('d03').kiraci]"), ['arama', '3', 'Yeni Ad'], 'yazarken')
    await a.js("document.activeElement.blur()")
    await a.bekle(400)
    assert 'Yeni Ad' in await a.js("document.getElementById('main').innerText"), 'kutudan çıkınca yenilenmedi'


@deneme('İki telefondan girilen aynı ödeme soruluyor (Y11)')
async def _(o):
    srv, a, b = await o.ikili()
    for t in (a, b):
        await t.js("EYLEM['hizli-odendi']({dataset:{id:'d01'}});EYLEM['hizli-odendi']({dataset:{id:'d02'}})")
    await a.esitle()
    await b.esitle()
    await a.esitle()
    await a.js("S.tab='ozet';ciz()")
    esit(await a.js("ciftOdemeler().length"), 4, 'iki dairenin kira ve aidatı')
    esit(await a.js("document.querySelectorAll('#main [data-act=cift-tamam]').length"), 4, 'karttaki soru')
    await a.js("document.querySelector('#main [data-act=cift-sil]').click();EYLEM['onay-evet']()")
    await a.js("while(document.querySelector('#main [data-act=cift-tamam]'))document.querySelector('#main [data-act=cift-tamam]').click()")
    await a.esitle()
    await b.esitle()
    esit([await t.js("[ciftOdemeler().length,DB.odemeler.filter(o=>o.donem==='2026-12').length]") for t in (a, b)], [[0, 7], [0, 7]], 'cevaptan sonra')
    v = ornek()
    v['odemeler'] += [odeme('y1', 'd01', 'kira', '2026-12', 5000, '2026-12-15', kim='a@x', kayit='2026-12-15T10:00:00Z'), odeme('y2', 'd01', 'kira', '2026-12', 5000, '2026-12-16', kim='b@x', kayit='2026-12-16T10:00:00Z')]
    t = await o.tel(v)
    esit(await t.js("ciftOdemeler().length"), 0, 'iki yarım ödeme çift sayılmaz')


@deneme('Eski sürüm kullanan telefon görünüyor, sürüm şartı eski telefonu durduruyor (O17)')
async def _(o):
    srv, a, b = await o.ikili()
    await a.js("DB._tel=null;esitle()")
    await a.esitle()
    e = await Telefon('E', srv).ac(o.t, sayfa=ESKI, bas=srv.bas)
    o.acik.append(e)
    e.surumsuz = True
    await e.giris('e@x')
    await e.js("daireBul('d01').petek=5;kaydetYerel()")
    await e.esitle()
    await a.esitle()
    esit(await a.js("[Object.keys(DB._eskiYazan).join(),senkHal().kod,daireBul('d01').petek]"), ['e@x', 'dikkat', 5], 'eski sürümle yazan')
    await a.js("senkSayfasi()")
    await a.bekle(200)
    metin = await a.js("document.getElementById('sheet-body').innerText")
    assert 'Eski sürümle kayıt gönderdi' in metin and 'bu telefon' in metin, metin[:400]
    srv.en_az_surum = 63
    await e.js("daireBul('d01').petek=6;kaydetYerel()")
    await e.esitle()
    esit(srv.belge('daireler', 'd01')['petek'], 5, 'kural eski sürümü durdurdu')
    await e.git(YENI)
    e.surumsuz = False
    esit(await e.esitle(), 'tamam', 'güncellenen telefon')
    await a.esitle()
    esit(await a.js("[Object.keys(DB._eskiYazan).length,daireBul('d01').petek]"), [0, 6], 'güncellenince bekleyen kayıt gitti')
    await a.js("DB.ayarlar.enAzSurum=80;kaydet()")
    await a.js("window.__surum=80")
    await a.esitle()
    await b.js("daireBul('d02').petek=8;kaydet()")
    r = await b.esitle()
    assert 'Yenile' in r, r
    esit([srv.belge('daireler', 'd02')['petek'], await b.js("daireBul('d02').petek")], [3, 8], 'eski düzendeki telefon göndermedi, kaydı duruyor')


@deneme('Üst banttaki işaret: hiç giriş yok, internet yok, oturum kapalı')
async def _(o):
    t = await o.tel()
    esit(await t.js("document.getElementById('senk-isaret').hidden"), True, 'giriş yapılmamış telefonda işaret')
    srv, a, b = await o.ikili()
    esit(await a.js("(e=>[e.hidden,e.className])(document.getElementById('senk-isaret'))"), [False, 'senk-isaret s-tamam'], 'eşitlendi')
    a.cevrimdisi = True
    await a.js("EYLEM['hizli-odendi']({dataset:{id:'d01'}})")
    await a.esitle()
    esit(await a.js("[document.getElementById('senk-isaret').className,senkHal().baslik,senkHal().metin.slice(0,15)]"), ['senk-isaret s-bekliyor', 'İnternet yok', '2 kayıt bekliyo'], 'internet yok')
    a.cevrimdisi, a.oturum_bozuk = False, True
    await a.js("DB._oturum.bitis=0")
    await a.esitle()
    esit(await a.js("[document.getElementById('senk-isaret').className,senkHal().baslik,SENK.bekleyen]"), ['senk-isaret s-hata', 'Oturum kapandı', 2], 'oturum kapalı')
    await a.js("EYLEM['hizli-odendi']({dataset:{id:'d02'}})")
    await a.bekle(1900)
    esit(await a.js("SENK.bekleyen"), 4, 'kapalıyken bekleyen')
    a.oturum_bozuk = False
    esit([await a.giris('a@x'), await a.js("SENK.giden")], ['birlesti', 4], 'yeniden giriş')
    await b.esitle()
    esit(await b.js("DB.odemeler.filter(o=>o.donem==='2026-12').length"), 4, 'öbür telefon')


@deneme('Önceki sürüme dönülünce kayıt kaybolmuyor, toplu yazma olmuyor')
async def _(o):
    v = ornek()
    v['konaklamalar'] = [konaklama('k0', '2026-12-10')]
    srv, a, b = await o.ikili(v)
    await a.js("EYLEM['hizli-odendi']({dataset:{id:'d01'}});daireBul('d02').petek=6;DB.ayarlar.saat=9;kaydet()")
    await a.esitle()
    await b.esitle()
    n = len(srv.yazilan)
    await b.git(ESKI)
    esit(await b.esitle(), 'tamam', 'eski sürümle eşitleme')
    esit(yazilan(srv, 'B')[-1:] and srv.yazilan[n:], [], 'eski sürümün yazdığı')
    await b.js("daireBul('d03').petek=2;kaydetYerel()")
    await b.esitle()
    await a.esitle()
    esit(await a.js("[daireBul('d03').petek,daireBul('d02').petek,DB.odemeler.length,DB.konaklamalar.length]"), [2, 6, 112, 1], 'yeni sürümlü telefon')


@deneme('Üç telefon rastgele işlem yapınca hepsi aynı kalıyor, kayıt eksilmiyor')
async def _(o):
    import rastgele
    for tohum, kayip in ((7, True), (8, False)):
        esit(await rastgele.dene(o.t, tohum, 110, kayip), [], 'tohum %d' % tohum)
