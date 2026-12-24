"""Uydurma apartman kayıtları. Gerçek kiracı bilgisi içermez; telefonlar kullanılmayan 0500 000 ile başlar."""
import random


def daire(no, **k):
    d = dict(id='d%02d' % no, no=str(no), olusturma='2026-01-01', odemeGunu=15, kira=10000, petek=3, elkAbone='1', suAbone='1', bos=False, ortak=False,
             eskiKiracilar=[], kiraci='Kiracı %d' % no, telefon='0500000%04d' % no, girisTarihi='2026-01-15', baslangic='2026-01', depozitoDurum='alindi',
             depozito=10000, aidatYaz=None, aidatKis=None)
    d.update(k)
    return d


def odeme(kimlik, did, tur, donem, tutar, tarih, **k):
    o = dict(id=kimlik, kayit=tarih + 'T10:00:00Z', daireId=did, tur=tur, donem=donem, tutar=tutar, tarih=tarih, sekil='Nakit', aciklama='')
    o['not'] = ''
    o.update(k)
    return o


def ornek(n=5, odenen_son_ay=11):
    """n daire; Ocak'tan odenen_son_ay'a kadar kira ve aidat ödenmiş."""
    ds = [daire(i) for i in range(1, n + 1)]
    od = []
    for d in ds:
        for a in range(1, odenen_son_ay + 1):
            ym = '2026-%02d' % a
            od.append(odeme('o%s%02dk' % (d['id'], a), d['id'], 'kira', ym, 10000, ym + '-15'))
            od.append(odeme('o%s%02da' % (d['id'], a), d['id'], 'aidat', ym, 1300 if a >= 10 or a <= 4 else 300, ym + '-15'))
    return dict(surum=1, daireler=ds, odemeler=od, taksitler=[], komur=[], notlar=[], silinenler=[], giderler=[], konaklamalar=[], konSilinen=[], giderSilinen=[],
                ayarlar=dict(hatirlatGun=[0], gecikme=True, gecikmeSiklik=3, bildirimDuzeni=2, saat=10, bildirimGoruldu='',
                             aidat=dict(yaz=300, kis=1300, kisBas=10, kisBit=4)), sonYedek='')


def konaklama(kimlik, giris, cikis='', cikti='', ucret=1500, alinan=0, **k):
    x = dict(id=kimlik, daire='2', ad='Misafir', tel='', giris=giris, cikis=cikis, cikti=cikti, ucret=ucret, alinan=alinan)
    x['not'] = ''
    x.update(k)
    return x


ADLAR = ('Deneme Bir,Deneme İki,Örnek Kişi,Uydurma Ad,Kısa Ad,Çok Uzun Soyadlı Deneme Kiracısıoğulları,Şule Örnek,Işık Deneme,Gül Uydurma,Ömer Örnek').split(',')


def apartman():
    """33 daireli, her tür kaydı içeren örnek (ekran denemeleri için)."""
    R = random.Random(3)
    ds, od, n = [], [], 0
    for i in range(1, 34):
        k = dict(kira=R.choice([8500, 9500, 10000, 11000, 12500, 14000]), petek=R.choice([2, 3, 3, 4]))
        bos = dict(bos=True, kiraci='', telefon='', girisTarihi='', baslangic='', depozitoDurum='')
        if i in (4, 19, 28):
            k.update(bos)
        elif i in (1, 33):
            k.update(bos, ortak=True)
            k['not'] = 'Depo' if i == 1 else 'Kapıcı dairesi'
        else:
            k.update(kiraci=ADLAR[n % len(ADLAR)], telefon='0500000%04d' % R.randint(0, 9999), girisTarihi='%d-%02d-15' % (2025 - R.randint(0, 2), R.randint(1, 12)),
                     depozitoDurum=R.choice(['alindi', 'alindi', 'alinmadi', '']), takipBas='2026-07')
            k['baslangic'] = k['girisTarihi'][:7]
            n += 1
            if R.random() < .15:
                k['suAbone'] = ''
        d = daire(i, **k)
        ds.append(d)
        if d['bos']:
            continue
        for a in range(7, 13):
            ym = '2026-%02d' % a
            if R.random() < (.55 if a == 12 else .985):
                t = '%s-%02d' % (ym, R.randint(5, 19))
                od.append(odeme('o%d_%s_k' % (i, ym), d['id'], 'kira', ym, d['kira'], t, kim='a@x', sekil=R.choice(['Nakit', 'Banka'])))
                od.append(odeme('o%d_%s_a' % (i, ym), d['id'], 'aidat', ym, 1300 if a >= 10 else 300, t, kim='b@x'))
        if R.random() < .6:
            od.append(odeme('o%d_kom' % i, d['id'], 'komur', '2026-2027', R.choice([10000, 29502, 15000]), '2026-11-20', kim='b@x'))
    v = ornek(0)
    v.update(daireler=ds, odemeler=od,
             konaklamalar=[konaklama('k0', '2026-12-18', ad='Deneme Bir', daire='5', tel='05000000001'), konaklama('k1', '2026-11-16', ad='Çok Uzun Soyadlı Misafir', daire='7', alinan=30000, tel='05000000002'),
                           konaklama('k2', '2026-12-05', '2026-12-08', '2026-12-08', alinan=4500, daire='9'), konaklama('k3', '2026-12-28', '2027-01-04', daire='12', tel='05000000003'),
                           konaklama('k4', '2026-11-20', '2026-11-25', '2026-11-25', alinan=3000, daire='9'), konaklama('k5', '2026-12-10', '2026-12-15', daire='41')],
             komur=[dict(sezon='2026-2027', tonFiyati=16390, petekKg=600, yuvarla=0, sonOdeme='2026-12-31', toplamTon=58, daireler={})],
             notlar=[dict(id='n%d' % i, daireId='d%02d' % (i * 3 + 2), metin=x, durum='bekliyor', tarih='2026-12-1%d' % i, kim='a@x', fotolar=[]) for i, x in enumerate(['Musluk damlatıyor', 'Kombi basıncı düşüyor', 'Kapı kilidi zor açılıyor'])],
             giderler=[dict(id='g%d' % i, kat=R.choice(['komur', 'tamir', 'elektrik', 'su', 'temizlik']), tutar=R.randint(500, 20000), tarih='2026-%02d-10' % R.randint(1, 12), aciklama='', kayit='x') for i in range(20)],
             silinenler=[dict(id='s' + od[0]['id'], odeme=dict(od[0]), silinme='2026-12-10', kim='a@x')])
    v['ayarlar']['tufe'] = 33.5
    ds[1]['teslimler'] = [dict(id='t1', tur='giris', tarih='2026-07-15', kiraci='Deneme Bir', kontrol=dict(duvar='iyi'), fotolar=[], anahtar='2', elk='123', su='45')]
    ds[1]['teslimler'][0]['not'] = 'Temiz teslim edildi'
    return v
