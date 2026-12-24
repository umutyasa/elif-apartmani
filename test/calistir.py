#!/usr/bin/env python3
"""Bütün denemeleri çalıştırır; biri kalırsa 1 ile çıkar ve sürüm yayınlanmaz.
   python3 test/calistir.py            hepsi
   python3 test/calistir.py günlük     adında geçenler (ekran taraması için: ekran)"""
import asyncio, re, sys, time
from playwright.async_api import async_playwright
import denemeler, ekran


async def main(suz):
    kalan, bilinen, gecen, bas = [], [], 0, time.time()
    async with async_playwright() as p:
        tarayici = await p.chromium.launch()
        ortam = denemeler.Ortam(tarayici)
        for ad, f, sonra in denemeler.DENEMELER:
            if suz and suz not in ad.lower():
                continue
            hata = ''
            try:
                await asyncio.wait_for(f(ortam), 60)
            except Exception as e:
                hata = re.sub(r'\s+', ' ', str(e) or type(e).__name__)[:400]
            try:
                await ortam.bitir()
            except AssertionError as e:
                hata = hata or str(e)[:400]
            if not hata:
                gecen += 1
                print('✓ ' + ad + (' — artık geçiyor, %s işaretini kaldırın' % sonra if sonra else ''), flush=True)
            elif sonra:
                bilinen.append(ad)
                print('· %s — bilinen hata, %s' % (ad, sonra), flush=True)
            else:
                kalan.append(ad)
                print('✗ %s\n    %s' % (ad, hata), flush=True)
        if not suz or suz == 'ekran':
            sorunlar = await ekran.tara(tarayici, print)
            if await ekran.kod_calisiyor_mu(tarayici):
                sorunlar.append('Girilen metin uygulamada kod olarak çalışıyor')
            for s in sorunlar:
                print('✗ ' + s, flush=True)
            kalan += sorunlar
        await tarayici.close()
    print('\n%d deneme geçti, %d kaldı, %d bilinen hata sırada (%.0f sn)' % (gecen, len(kalan), len(bilinen), time.time() - bas))
    return 1 if kalan else 0


if __name__ == '__main__':
    sys.exit(asyncio.run(main(' '.join(sys.argv[1:]).lower())))
