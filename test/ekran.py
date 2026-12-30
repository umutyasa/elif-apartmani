"""Ekran taraması: her menü ve alt sayfa açılıyor mu, yana taşıyor mu, düğme yazısı kesiliyor mu, girilen metin kod olarak çalışıyor mu."""
from sunucu import Sunucu, Telefon
from veri import apartman

SEKMELER = ['ozet', 'daireler', 'gunluk', 'komur', 'gecmis', 'ayarlar']
# Alt sayfa adı → açan komut (id: dolu daire, bos: boş daire)
SAYFALAR = [
    ('Daire', "daireSayfasi(id)"), ('Boş daire', "daireSayfasi(bos)"), ('Daire düzenle', "daireFormu(id)"), ('Yeni daire', "daireFormu(null)"), ('Yeni kiracı', "daireFormu(bos,true)"),
    ('Kiracı çıkışı', "kiraciCikisSayfasi(id)"), ('Ödeme gir', "odemeFormu({daireId:id})"), ('Ödemeyi düzenle', "odemeFormu({id:DB.odemeler[0].id})"), ('Toplu giriş', "topluSayfasi(id)"),
    ('Kira artışı', "artisSayfasi(id)"), ('Artış mesajı', "artisMesajSayfasi(id)"), ('Hesap dökümü', "dokumSayfasi(id)"), ('Teslim formu', "teslimFormu(id,'giris')"), ('Teslim kaydı', "teslimSayfasi('d02','t1')"),
    ('Sözleşme', "sozlesmeSayfasi(id)"), ('Sözleşme önizleme', "sozlesmeSayfasi(id);EYLEM['sozlesme-onizle']({dataset:{id:id}})"), ('İlan', "ilanSayfasi(bos)"), ('Kömür fiyatı', "komurAyarSayfasi()"),
    ('Kömür hesaplama', "komurHesapSayfasi()"), ('Daire kömürü', "komurKgSayfasi(id)"), ('Abonelikler', "abonelikSayfasi()"), ('Arıza ve işler', "islerSayfasi()"), ('Arıza düzenle', "isFormu(DB.notlar[0].id)"),
    ('Silinenler', "silinenlerSayfasi()"), ('Rapor', "raporSayfasi()"), ('Giderler', "giderlerSayfasi()"), ('Gider ekle', "giderFormu(null)"), ('Sırayla hatırlat', "hatirlatSayfasi()"),
    ('Ödeme işaretle', "odemeIsaretSayfasi([id])"), ('Gelen bildirimler', "S.bSekme='gelen';bildirimSayfasi()"), ('Yaklaşan bildirimler', "bildirimSayfasi();S.bSekme='yaklasan';sayfaCiz()"),
    ('Rehber', "yardimSayfasi()"), ('Öğretici', "ogreticiSayfasi()"), ('Metinden yükle', "metinSayfasi()"), ('Yeni konaklama', "konFormu(null)"), ('Konaklama düzenle', "konFormu('k1')"),
    ('Alınmayan listesi', "konListeSayfasi('kalan','2026-12')"), ('Kazanılan listesi (yıl)', "konListeSayfasi('kaz','2026')"), ('Konaklama ödemesi', "EYLEM['kon-odeme']({dataset:{k:'k0'}})"),
    ('Kira sorusu açık', "daireFormu(id);var e=document.getElementById('d-kira');e.value='99.999';e.dispatchEvent(new Event('input',{bubbles:true}))"),
    ('Ödeme uyarısı', "var o=DB.odemeler[0];odemeFormu({daireId:o.daireId,tur:o.tur,ay:o.donem});document.getElementById('o-tutar').value='1.234.567';odemeKaydet()"),
    ('Kayıt kontrolü', "DB.odemeler.push(Object.assign({},DB.odemeler[0],{id:'c1'}),Object.assign({},DB.odemeler[1],{id:'c2',daireId:'yok'}));DB.daireler[1].tc='1';IDX=null;kontrolSayfasi()"),
    ('Eski kiracılı daire', "var d=daireBul(id);d.eskiKiracilar=[{ad:'Çok Uzun Soyadlı Eski Kiracısıoğulları',giris:'2024-01',cikis:'2025-01',telefon:'05000000009',depozito:12500,depozitoDurum:'alindi',depozitoIade:null,komurKalan:[{sezon:'2024-2025',kalan:29502}],onceki:{kira:1}}];daireSayfasi(id)"),
    ('Eski kiracı dökümü', "dokumSayfasi(id,'2024-01|2025-01')"), ('Depozito iadesi', "depozitoIadeSayfasi(id,'2024-01|2025-01')"),
    ('Ortak kayıt', "DB._oturum={email:'uzun.bir.eposta.adresi@x'};DB._yansi={daireler:{d02:'{}'}};DB._eskiYazan={'b@x':'2026-12-20T07:00:00Z'};DB._cakisma=[{z:Date.now(),kol:'daireler',id:'d02',alan:'kira',kalan:'12000',giden:'11500'}];SENK.hatali={'daireler/d05':{oz:1,mesaj:FOTO_COK}};SENK.telefonlar=[{id:'c1',kim:'a@x',surum:60,zaman:'2026-12-20T07:00:00Z'}];DB._ek={n:1,odemeler:[DB.odemeler[0]]};senkSayfasi();DB._oturum=DB._yansi=null;DB._eskiYazan={};DB._cakisma=[];SENK.hatali={};delete DB._ek"),
    ('Yedek seçimi', "yedekSecSayfasi(Object.assign(temizVeri(),{odemeler:DB.odemeler.concat([Object.assign({},DB.odemeler[0],{id:'yeni1'})])}))"), ('Parolalı yedek', "parolaSayfasi(null)"),
    ('Bildirim sağlığı', "DB._oturum={email:'a@x'};saglikSayfasi();DB._oturum=null"), ('Telefondaki yedekler', "yedekListesiSayfasi()"), ('Bilgi', "window.__kurtar='yedek-2026-12-19.json';acilisHaberi();window.__kurtar=''"),
    ('Ortak kullanım ayarı', "ayarSayfasi('hesap')"), ('Aidat ayarı', "ayarSayfasi('aidat')"), ('Artış ayarı', "ayarSayfasi('artis')"), ('Hatırlatma ayarı', "ayarSayfasi('hatirlatma')"),
    ('Ödenmiş ayları tamamla', "aidatTamamSayfasi({yeni:{yaz:500,kis:1600,kisBas:10,kisBit:4},ay:'2026-01',duz:false})"),
    ('Yedek ayarı', "ayarSayfasi('yedek')"), ('Görünüm ayarı', "ayarSayfasi('gorunum')"), ('Kilit ayarı', "ayarSayfasi('kilit')"), ('Uygulama ayarı', "ayarSayfasi('uygulama')"),
    ('Onay', "onayla('Bu ödeme kaydı silinecek.','Ödemeyi sil',function(){})"),
]
EKRANLAR = [('360 açık', 360, 740, 'acik', '1'), ('360 koyu', 360, 740, 'koyu', '1'), ('360 büyük yazı', 360, 740, 'acik', '1.24'), ('320', 320, 640, 'acik', '1'), ('412', 412, 900, 'acik', '1.12'), ('yatay', 740, 360, 'acik', '1')]
OLC = """(kapsam)=>{var B=kapsam==='sheet'?document.getElementById('sheet-body'):document.getElementById('main'),W=innerWidth;if(kapsam==='sheet'&&document.getElementById('sheet').hidden)return ['sayfa açılmadı'];
 var g=e=>{var r=e.getBoundingClientRect();return r.width>0&&r.height>0},l=[];
 if(B.scrollWidth>B.clientWidth+2)l.push('yana kayıyor '+(B.scrollWidth-B.clientWidth)+' px');
 [...B.querySelectorAll('*')].forEach(e=>{if(!e.children.length&&g(e)&&e.getBoundingClientRect().right>W+2&&!e.closest('.filters,.scroll-x')&&(e.textContent.trim()||/INPUT|SELECT|TEXTAREA/.test(e.tagName)))l.push('taşan: '+(e.textContent.trim()||e.id).slice(0,24))});
 [...B.querySelectorAll('button,a.btn')].forEach(e=>{if(g(e)&&e.scrollWidth>e.clientWidth+2)l.push('yazısı kesilen düğme: '+e.textContent.trim().slice(0,24))});
 [...B.querySelectorAll('*')].forEach(e=>{if(!e.children.length&&g(e)&&/₺/.test(e.textContent)&&e.scrollWidth>e.clientWidth+1&&getComputedStyle(e).overflow!=='visible'&&!/INPUT|TEXTAREA/.test(e.tagName))l.push('kesilen tutar: '+e.textContent.trim().slice(0,24))});
 return [...new Set(l)].slice(0,4)}"""


async def tara(tarayici, yaz):
    """Bütün sayfaları bütün ekranlarda açar; bulunan sorunları döndürür."""
    sorunlar, n = [], 0
    v = apartman()
    for ad, w, h, tema, yazi in EKRANLAR:
        t = await Telefon(ad, Sunucu()).ac(tarayici, v, w=w, h=h, ayar={'elif-tema': tema, 'elif-yazi': yazi})
        await t.js("window.id='d02';window.bos='d04'")
        # Dokunma alanını büyüten görünmez katman ölçüye karışmasın
        await t.pg.add_style_tag(content='button::after,a.btn::after{display:none!important}')
        for s in SEKMELER:
            await t.js("YIGIN=[];sayfaCiz();S.tab='%s';ciz()" % s)
            n += 1
            sorunlar += ['%s · %s: %s' % (ad, s, x) for x in await t.pg.evaluate(OLC, 'main')]
        await t.js("S.tab='ozet';ciz()")
        for s, k in SAYFALAR:
            n += 1
            try:
                await t.js("YIGIN=[];sayfaCiz();(()=>{%s})()" % k)
            except Exception as e:
                sorunlar.append('%s · %s: açılmadı (%s)' % (ad, s, str(e).split('\n')[0][:120]))
                continue
            await t.bekle(30)
            sorunlar += ['%s · %s: %s' % (ad, s, x) for x in await t.pg.evaluate(OLC, 'sheet')]
        sorunlar += ['%s · sayfa hatası: %s' % (ad, x) for x in t.hatalar]
        await t.ctx.close()
    yaz('%d sayfa görünümü tarandı' % n)
    return sorunlar


ZARARLI = '"><img src=x onerror="window.__calisti=1">'
YAZI_ALANLARI = ('kiraci', 'ad', 'not', 'kiraciNot', 'telefon', 'tel', 'aciklama', 'metin', 'elkAbone', 'suAbone', 'no', 'daire', 'kim', 'sekil')


def zehirle(x, anahtar=''):
    if isinstance(x, dict):
        return {k: zehirle(v, k) for k, v in x.items()}
    if isinstance(x, list):
        return [zehirle(v, anahtar) for v in x]
    return x + ZARARLI if isinstance(x, str) and anahtar in YAZI_ALANLARI else x


async def kod_calisiyor_mu(tarayici):
    """Ad, not, telefon gibi alanlara yazılan metin hiçbir sayfada kod olarak çalışmamalı."""
    t = await Telefon('zararlı metin', Sunucu()).ac(tarayici, zehirle(apartman()))
    await t.js("window.id='d02';window.bos='d04'")
    for s in SEKMELER:
        await t.js("YIGIN=[];sayfaCiz();S.tab='%s';ciz()" % s)
    for _, k in SAYFALAR:
        await t.js("YIGIN=[];sayfaCiz();try{(()=>{%s})()}catch(e){}" % k)
        await t.bekle(10)
    await t.bekle(200)
    r = await t.js("window.__calisti||0")
    await t.ctx.close()
    return bool(r)
