#!/usr/bin/env python3
"""Depo herkese açık: kodda telefon, IBAN, T.C. kimlik no, e-posta ya da elle yazılmış kiracı bilgisi varsa durur.
Bulunan değer ekrana yazılmaz, yalnız dosya ve satır söylenir (derleme günlüğü de herkese açık)."""
import re, subprocess, sys

IZINLI = re.compile(r'0?5000000?\d{3,4}')  # denemelerdeki uydurma numaralar
KURALLAR = [
    ('cep telefonu', re.compile(r'(?<![\w.])(?:\+?90[\s-]?|0)?5\d{2}[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}(?![\w.])')),
    ('IBAN', re.compile(r'\bTR\d{2}(?:\s?\d{4}){5}\s?\d{2}\b')),
    ('e-posta', re.compile(r'[\w.+-]+@[\w-]+\.(?:com|net|org|edu|gov|tr)\b', re.I)),
    ('elle yazılmış kiracı bilgisi', re.compile(r"\b(?:kiraci|telefon|kefilAd|kefilTel|girisTarihi)\s*(?:===?|=)\s*'[^']{4,}'")),
]


def tc_mi(s):
    d = [int(c) for c in s]
    return d[0] and d[10] == sum(d[:10]) % 10 and d[9] == (7 * sum(d[0:9:2]) - sum(d[1:8:2])) % 10


def main():
    bulunan = []
    for yol in subprocess.run(['git', 'ls-files', '-z'], capture_output=True, text=True, check=True).stdout.split('\0'):
        if not yol:
            continue
        try:
            satirlar = open(yol, encoding='utf-8').read().split('\n')
        except (UnicodeDecodeError, IsADirectoryError, FileNotFoundError):
            continue
        for n, satir in enumerate(satirlar, 1):
            for ad, kural in KURALLAR:
                if yol.startswith('test/') and ad.startswith('elle'):
                    continue  # denemelerdeki kiracılar uydurma
                if any(not IZINLI.fullmatch(re.sub(r'\D', '', m.group())) for m in kural.finditer(satir)):
                    bulunan.append((ad, yol, n))
            if any(tc_mi(x) for x in re.findall(r'(?<!\d)[1-9]\d{10}(?!\d)', satir)):
                bulunan.append(('T.C. kimlik no', yol, n))
    for ad, yol, n in bulunan:
        print('✗ %s:%d · %s' % (yol, n, ad))
    print('Kişisel veri taraması: %d bulgu' % len(bulunan))
    return 1 if bulunan else 0


if __name__ == '__main__':
    sys.exit(main())
