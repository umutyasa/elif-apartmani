# Denemeler

Her yayından önce GitHub'da kendiliğinden çalışır (`.github/workflows/build.yml`). Biri kalırsa sürüm yayınlanmaz.

```
pip install -r test/requirements.txt && python3 -m playwright install chromium
ESKI=<yayındaki index.html, app.js, app.css, senk.js klasörü> python3 test/calistir.py
python3 test/calistir.py günlük    # adında geçenler
python3 test/calistir.py ekran     # yalnız sayfa taraması
python3 test/kisisel_veri.py       # kodda kişisel veri var mı
```

- `sunucu.py`: sahte ortak kayıt sunucusu ve sahte telefon. Gerçek Firebase'e istek gitmez.
- `veri.py`: uydurma apartman. Gerçek kiracı bilgisi konmaz; telefonlar 0500 000 ile başlar.
- `denemeler.py`: hesap, giriş yolları ve eşitleme kuralları. `bilinen='Aşama N'` yazanlar düzeltmesi sırada olan hatalardır, yayını durdurmaz; düzelince işaret kaldırılır.
- `ekran.py`: bütün menü ve alt sayfaları altı ekranda açar; taşan yazı, kesilen düğme ve tutar, sayfa hatası arar.

Yeni özellik eklenince denemesi de eklenir; yeni alt sayfa `ekran.py` içindeki `SAYFALAR` listesine yazılır.

`rastgele.py`: üç telefon rastgele işlem yapar, internet kesilir, yanıt kaybolur. Eşitleme değişince uzun çalıştırılır: `python3 test/rastgele.py 20 200`.
