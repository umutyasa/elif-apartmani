# Elif Apartmanı – bakım notu

33 daireli apartmanın kira, aidat, kömür, depozito, abonelik ve arıza takibi. Kullanıcılar Türkçe konuşur; arayüz metinleri Türkçe.
Kiracı verisi bu depoda YOKTUR ve konmamalıdır (depo herkese açık). Veri gerekiyorsa kullanıcıdan yedek dosyası istenir.

## Yapı
- Android WebView uygulaması. Arayüz: `app/src/main/assets/` → `index.html`, `app.js` (tüm mantık), `app.css`, `senk.js` (Firebase eşitleme).
- Java köprüsü `window.Android` (`MainActivity.java`): load/save, hatırlatmalar (`Reminders`, `ReminderReceiver`), `http` (CORS'suz istek), otomatik yedek (`AutoBackup`, `_` ile başlayan anahtarları/oturum bilgisini yazmaz), paylaşım (`PaylasProvider`), uygulama içi APK kurulumu (`Updater`, `InstallReceiver`).
- `app.js` sonunda `module.exports` var; `node` ile birim denemesi yapılabilir.

## Sürüm çıkarma
- `main`'e push → GitHub Actions (`.github/workflows/build.yml`): önce `test/` denemeleri, hepsi geçerse imzalı APK derlenir, `v<run_number>` sürümü açılır; APK + web dosyaları + `web.json` yüklenir. Deneme kalırsa sürüm çıkmaz. `app/`, `native_api.txt` ya da gradle dosyaları değişmediyse de sürüm çıkmaz.
- Push'tan önce denemeler burada da çalıştırılır: `ESKI=<yayındaki web dosyaları> python3 test/calistir.py` ve `python3 test/kisisel_veri.py`. Değişen her kuralın denemesi `test/denemeler.py`'ye eklenir (bkz. `test/README.md`).
- Geri dönüş: aynı iş akışı elle çalıştırılıp `geri` kutusuna eski sürüm numarası yazılır (o sürümün kodu yeni numarayla yayınlanır). `prova` işaretliyse telefonlara gitmeyen ön sürüm çıkar. `deneme/...` dallarında yalnız denemeler çalışır.
- Commit mesajında `[skip ci]` denemeleri de atlar (yalnız belge değişikliklerinde).
- Anahtar: `keystore/elif.jks` (alias `elif`). Değiştirilirse eski kurulumların üstüne kurulamaz.
- Sıcak güncelleme: uygulama `web.json`'a bakar; `native <= NATIVE_API` ise yalnız web dosyalarını indirir ("Yenile" bandı). Java/manifest değişirse ya da yeni web dosyası eklenirse `native_api.txt` artırılır → kullanıcıya APK güncellemesi önerilir. Bu yüzden yeni kod mümkünse `app.js` içine eklenir.
- APK bağlantısı: https://github.com/umutyasa/elif-apartmani/releases/latest/download/ElifApartmani.apk

- Android tarafı değişince `deneme/...` dalına gönderilip “Sanal telefon” iş akışı (`test/telefon.py`: Android 8, 12, 14, 16; yayındaki APK'nın üstüne kurulum) geçmeden `main`'e alınmaz. Java burada derlenemez (SDK yok), derleme hatası da orada görünür.
- Prova sürümü `deneme` adlı ön sürüme yazılır; Ayarlar → “Deneme sürümlerini bu telefona getir” açık telefona gider.

## Firebase (proje `elif-apartmani`, Spark planı)
- Firestore REST + Identity Toolkit REST, `Android.http` üzerinden.
- Yol: `apartman/elif/{daireler, odemeler, notlar, silinenler, genel}`; belge alanları `json`, `kim`, `silindi`, `zaman` (REQUEST_TIME), `surum` (yazan ekran sürümü). `telefonlar/{cihaz}`: hangi telefon hangi sürümde. `genel` bölümüne `ayar` dışında belge EKLENMEZ (62 ve öncesi onu ayar sanar).
- Eşitleme (`senk.js` başındaki açıklamaya bak): önce al (`zaman > son`, son 2 dakika yeniden okunur), üç yönlü birleştir (`birlestir`: taban `DB._yansi`), sonra koşullu gönder (`currentDocument`); reddedilirse `batchGet` → birleştir → yeniden dene. 30 sn'de bir, açılışta ve kayıttan 1,5 sn sonra. Bütün işler `kilitle` sırasından geçer.
- Aynı alan iki yerde değiştiyse son yapılan kalır (`DB._cakisma`), silme düzeltmeyi yener. Yeni liste alanının öğelerinde `id` yoksa `OGE_ANAHTARI`na anahtar eklenir. Birleşmede özel davranması gereken alan `birlestir` içine yazılır.
- Kayıt nesnesi eşitlemede yenilenmez, içi değişir (`yerineYaz`). Form açıkken gelen değişiklik `aradaBirlestir` ile `kaydet()` içinde birleşir; formlar ayrıca bir şey yapmaz, yeter ki `kaydet()` çağrısı `sayfaKapat()`tan önce olsun.
- Yeni veri düzeni eski sürümle yazılamayacaksa `ayarlar.enAzSurum` yükseltilir: daha eski ekran göndermez, “Yenile” der (63 ve sonrası). 62 ve öncesini Firebase'deki kural durdurur (`firestore.rules`, 30.12.2026'da yayınlandı): her yazmada `surum` alanı bulunmalı.
- Kurallar e-posta izin listesiyle korunur; kayıt (sign-up) kapalı; App Check zorunlu DEĞİL (açılırsa eşitleme durur).

## Veri kuralları
- Kiracıya ya da daireye özel düzeltme koda YAZILMAZ (depo herkese açık); düzeltme uygulamanın içinden yapılır. `test/kisisel_veri.py` yayını durdurur.
- `d.kira` doğrudan değiştirilmez: `kiraDegistir(d, yeni, ay)` (o aydan itibaren), `kiraDuzelt` (eski tutar yanlıştı), `kiraYeniDonem` (kiracı değişti / boş daire). Böylece geçmiş aylar ve çıkan kiracının borcu bozulmaz. Dolu daire boş yapılırken hep kiracı çıkışı açılır (`cikisGerekir`).
- `normalize` eşitlemeden önce çalışır: oraya eklenen varsayılan, güncellenen telefonda yerel değişiklik sayılır. “Yayındaki sürümden geçiş” denemesi, güncellemenin tek başına bir şey yazmadığını denetler.
- Aidat da aydan başlar: `aidatDegistir(yeni, ay, duzelt)`; önceki değerler `ayarlar.aidatGecmis` (`aidatAyari(ym)`). Ödenmiş ayları eksik bırakan değişiklikte `aidatTamamSayfasi` açılır: işaretli ayların aidat ödemesi yeni tutara tamamlanır. Ay ortası giriş/çıkışın kirası `d.ayKira[ym]` (`ayKirasi`). `kiraBorclari` dairenin bütün borcu, `kiraciBorclari` yalnız şimdiki kiracınınki; kiracıya giden her metin ikincisini kullanır.
- Kiracı çıkışı `eskiKiracilar` öğesine `cikisTarihi, depozitoDurum, depozitoIade, kesinti, komurKalan, onceki` yazar; `onceki` “Çıkışı geri al” içindir. Artış `artisSil` ile geri alınır, “bu yıl yok” `d.artisYok`.
- Günlük ödemeleri `konOdemeEkle / konOdemeSil` ile yazılır (`k.odemeler`, `k.alinan` = liste + eskiden toptan yazılan). `alinan` elle artırılmaz.
- Kayıt kontrolü (`kayitKontrol`) yalnız listeler; her düzeltme onayla yapılır. Ödeme şekli kendiliğinden seçilmez (konut kirası bankadan ödenmeli).
- Olağan dışı giriş (`odemeUyarilari`, `konUyarilari`, `aidatUyarisi`, `tarihUyarisi`) kaydetmeden önce `uyariSor(act, uyarilar, fn)` ile sorulur: form kapanmaz, ikinci dokunuş kaydeder.
- Günlük tutarları döneme göre hesaplanır: `konGeceKap / konKazanc / konAlinan / konKalanKap (k, 'YYYY-AA' ya da 'YYYY')`; ayların toplamı konaklama toplamına eşittir. Geri alma ve sonradan çalışan işlemler kaydı kimliğiyle yeniden bulur (`konBul`), çünkü eşitleme nesneyi yenilemiş olabilir.
- Giderler (`DB.giderler`) ve konaklamalar ortak `genel` belgesinde eşitlenir (yeni Firestore koleksiyonu açmamak için). Kayıt kayıt birleşir; eski sürümler için değişiklikte `degDamga` (`deg`), silmede kimlik `DB.konSilinen` / `DB.giderSilinen`'e eklenir. Bu listelere yeni değiştirme/silme yolu eklenirse ikisi de unutulmamalı.
- Ay sonu özeti: her ayın 20'sinde `ayOzetiBildirimi` (tür `ozet`).
- native_api 10: köprünün ekransız kısmı `Kopru.java`, ekranlı kısmı `MainActivity.Bridge`. Arka plan eşitlemesi `ArkaPlan` (JobService, 6 saatte bir): ekransız WebView aynı `app.js`'i açar (`BR.arkaPlan` var → `baslat` yalnız eşitler, `BR.arkaBitti`), uygulama açılınca `ArkaPlan.durdur()`. Giriş anahtarı ayrı dosyada (`oturum.json`, `yazilacak()`; `load` geri ekler), telefon yedeğine girmez. Kayıt dosyası: `Storage.veriYaz/veriOku` (geçici dosya + `.bak`, bozuksa kopya, `BR.kurtarilan`). Ekran sürümü `BR.acildi()` demezse 25 saniyede ya da üçüncü açılışta öncekine döner (`Updater.geriAl`; `app.js` içindeki `BR.acildi(` yazısı buna işarettir, kaldırılmaz). Güncelleme GitHub API'sini kullanmaz; `web.json` içinde dosya özetleri vardır, listeye yeni dosya eklenirse telefon onu da indirir. Telefon yedekleri `yedek-GÜN[-son|-once-SAAT].json`, 14 gün. Sayfada güvenlik kuralı (CSP) var: satır içi `onclick`/`<script>` çalışmaz, `http` yalnız üç Google adresine gider. Fotoğrafların orta boyu Firestore `fotolar` bölümünde (`fotoEsitle/fotoGetir`), dosya silmek için `fotoYokEt`. Kilit açıkken bildirim ve kutucukta ad/tutar yok (`Reminders.gizli`).
- native_api 9: depo `umutyasa/elif-apartmani` (Updater RELEASE_API ve APK_URL). Sade mod `localStorage elif-sade` → `body.sade .gelismis` gizlenir; hızlı kayıt `komutCoz` (Özet başı); kira artışı WhatsApp mesajı `artisMesaji/artisMesajSayfasi`, `d.artisBildirim {donem,tarih,kim}`; gecikenlere sırayla hatırlatma `hatirlatSayfasi`, `d.sonHatirlatma`. Günübirlik ayrı sekme "Günlük" (`vGunluk`), daire sayfalarından bağımsız: `DB.konaklamalar [{daire,ad,tel,giris,cikis(planlanan, boş olabilir),cikti(gerçek çıkış),ucret,alinan,not}]`; çıkmayan misafirin geceleri bugüne kadar işler (`konBitis`), "Çıktı" düğmesi `kon-cikti` ortak `genel` belgesinde eşitlenir; kira raporuna KARIŞMAZ, kendi yıllık özeti `gunlukYillikKart` Günlük sekmesinde. Sekme düzeni: özet (💰 Kazanılan = gece×ücret, ✅ Tahsil, ⏳ Alınmayan) → 🟢 Şu an kalanlar → 🔵 Rezervasyonlar → ⚪ Ay çıkanları → ⏳ önceki aylardan alınmayan → 📊 yıllık; kart `konKart` (renkli sol şerit + çipler), düğmeler 💵 Ödeme al (`kon-odeme`, alinan'a ekler) / 🚪 Çıktı / 💬 WhatsApp. Özet kutuları `kon-liste` → `konListeSayfasi(tip kaz|tahsil|kalan, ay ya da yıl)`; çipler `kon-git` ile bölüme kaydırır. Güncelleme kontrolü uygulamaya dönüşte 20 dk’da bir. Alt menü 6 sekme (flex). Telefon bildirimi `bildirimBicimle` (emoji + daire başına satır), kayıttan okurken `bildirimSadele`.
- native_api 8: `Android.yazdir(html, ad)` (PrintManager → PDF kaydet/yazdır); kira sözleşmesi taslağı `sozlesmeSayfasi/sozlesmeHtml` (kiraya veren, adres, IBAN `ayarlar`da saklanır; kiracı T.C. kaydedilmez). Takvim Özet başında `takvimKarti`; gece modu `localStorage elif-tema` (acik/koyu/oto) → `body.koyu` token geçersiz kılmaları.
- native_api 7: fotoğraf (WebChromeClient onShowFileChooser → kamera/galeri; `Android.fotoKaydet/fotoKlasor/fotoVar/fotoSil/fotoPaylas`, büyük hal files/foto, küçük kopya `k` kayıtta eşitlenir). Teslim kayıtları `d.teslimler` (giriş/çıkış, kontrol, sayaçlar, fotolar; çıkış girişle karşılaştırılır); arızalarda `n.fotolar`. Global ad çakışmasına dikkat (TUR = ödeme türü adları; öğretici durumu TURD).
- native_api 6 (zengin kutucuk: üst bant, durum, ilerleme çubuğu, 3 kutu, uyarılar renkli baloncuklarda: depozito/arıza/artış); native_api 4: bildirimde "Ödendi işaretle" (Intent extra `eylem=odendi` → `Android.bekleyenEylem()` → `odemeIsaretSayfasi`), ana ekran kutucuğu `ElifWidget` (`Android.setWidget(json)`, `widgetGuncelle`), uygulama kilidi (KeyguardManager, `Android.setLock/getLock/lockAvailable`).
- Yazı boyutu: her telefonda `localStorage['elif-yazi']` → body zoom + `body.buyuk`; dar satırlarda rozetler container query ile ikona döner.
- TÜFE (`ayarlar.tufe`) → `oneriKira`; ilan telefonu `ayarlar.ilanTel`; boş daire başlangıcı `bosBas`; Mart'ta `beyanBildirimi`.
- Tutar girişinde `sayi()` "2.400" gibi binlik noktayı tanır.
- Kira ve aidat ayın 15'inde; aylık borç = kira + aidat. Aidat yaz 300, kış 1300 (Ekim–Nisan).
- Kömür: petek başı 600 kg × ton fiyatı; boş ve kiraya verilmeyen daireler "Ev sahibi payı".
- Depozito toplam borca sayılmaz. Kira artışları `kiraArtislari` geçmişiyle tutulur (eski aylar eski tutarda).
- Hatırlatmalar: vade günü, sonra ödenmezse 3 günde bir; alınmamış depozito 10 günde bir.

- Yarım form: `formHazirla/formOku/formYaz/taslakSakla` her kaydet düğmeli sayfada kendiliğinden çalışır (alanların `id`si olmalı); kayıt `kaydet()` ile olursa taslak silinir. Güncelleme sonrası kısa not `SURUM_NOTU` (yeni sürümde `id` ve satırlar değiştirilir).
- Dışa aktarma `csvPaylas(satirlar, ad)` ile (Türkçe Excel: `;` ve ondalık virgül). Uzun listeler parça parça açılır.

- Silme: her kayıt türü `silinenEkle(tur, kayit, daireId)` ile Silinenler'e gider, `geriGetir` geri koyar (30 gün). Yeni silme yolu eklenirse bu çağrı unutulmaz.
- Yan bölümler (Firestore `gecmis`, `yedek`): değişiklik geçmişi (`gunlukEkle/gunlukGonder`, alan adları `ALAN_ADI`) ve haftalık kopya (`haftalikKopya`, 330.000 harflik parçalar, 12 hafta). Telefonlara inmez, `arkaIsler` ile asıl eşitlemeden sonra yazılır; yazılamaması eşitlemeyi durdurmaz.
- Yedek yükleme `W.onImport` → `yedekSecSayfasi` (eksikleri ekle / tamamen değiştir); dosyadan gelen kimlikler `kimlikTemizle`den geçer. Sayfa hatası `guvenliCiz` ile kart olur, `hataYaz` saklar (denemelerde hata sayılır).

- Ayarlar: `vAyarlar` gruplu liste, her satır `ayarSayfasi(k)` (`AYAR_SAYFA`) açar; ayar sayfası açıkken `ciz()` onu da yeniler (`ustAyar`). Rehber'den açma `ayar:<k>`, öğreticide adımın `ay` alanı. Yeni ayar yeni kart olarak değil, uygun sayfaya eklenir; bütün yedek işleri `ayarYedek` içindedir.
- Özet sırası: hızlı kayıt, ayın toplamı (`.ay-toplam`), gecikenler, 7 gün, çift kayıt, artış, depozito, eksik bilgi, takvim, kömür, arıza, rapor. Sağ alttaki düğme aşağı kaydırınca çekilir (`.fab.gizli`).

## Kullanıcı tercihleri
- Kopyalanacak her şey (bağlantı, metin, numara) mesajda kod bloğu içinde verilir.
- Elektrik abone no zorunlu değil; telefonun yanında kopyalama düğmesi yok; toplu onay yok.
- Daire listesinde arama/WhatsApp düğmesi yok (daire sayfasında var); kira ve aidat ayrı satırlarda; sağ sütunda petek rozeti (gerçekçi petek simgesi + sayı, altında isteğe bağlı "petek" yazısı: Ayarlar → Görünüm, `elif-petek-yazi`) ve altında ödeme düğmesi.
- Uygulama "gardırop gibi" düzenli olmalı: gereksiz açıklama/tekrar yok, bilgiler hizalı, aranan kolay bulunur.
- Bildirim ve geçmiş: gün başlıklarıyla gruplu; her tür kendi rengi/ikonu. "İlk yükleme" notları gösterilmez (`odemeNotu`).
- Üst bant: logo + ad + canlı tarih-saat (`saatGoster`), kep (Öğretici, `TURLAR` adım adım tur: ekranı karartıp düğmeyi sarı çerçeveyle gösterir), ? (Rehber, `REHBER` soru-cevap + "Göster" → `yardim-git`) ve zil; dönem seçici ikinci satırda. Rehberi ve öğreticiyi yeni özellik eklendikçe güncelle.
- Kelimeler satır sonunda bölünmez (body hyphens: manual, overflow-wrap: break-word); "e‑posta" bölünmeyen tire (U+2011) ile yazılır.
- Tasarım sade, ikonlar tutarlı ve az; her kart başlığı `baslik(ikon, metin)` ile.
- Görünüm: renk, gölge ve malzeme `app.css` sonundaki "Görsel katman" değişkenlerinden gelir (`--dugme`, `--plaka`, `--golge`, `--kabarik`; gece modu aynı adları değiştirir). Yeni düğme/kart bunları kullanır, ayrı renk geçişi yazılmaz. Boş sayfa `bosDurum(çizim, metin)`; sayfa açılış hareketi `tazele` (yalnız ilk açılışta, yeniden çizimde yok). Emojiler ekranda `resimli()` ile üç boyutlu resme çevrilir (yazı yerinde kalır). Resimler `araclar/gorsel.py` ile `app.css` içine yazılır (sıcak güncelleme yeni dosya indirmez); yeni emoji eklenince yeniden çalıştırılır.
- Özet'te `cepheHtml`: her pencere bir daire, rengi seçili ayın durumu; dokununca daire açılır.
- İşlemi yapan kişi e-posta değil adla görünür: `senk.js` → `KISI_ADLARI` (e-postanın `epostaIzi` parmak izi → ad). Depo açık olduğu için e-posta yazılmaz. Umut (kullanıcı), Murat (babası), Ömer (kardeşi). Yeni kişi eklenince izi hesaplanıp eklenir.
