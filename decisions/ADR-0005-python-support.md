# ADR-0005: Python destek matrisi

Durum: Kabul edildi (2026-12-13) · Tarih: 2026-12-10 · Karar sahibi: depo sahibi

## Bağlam

v0.1 taban sürüm olarak 3.11'i ve CI matrisi olarak 3.11–3.13'ü önermişti. Python geliştirici kılavuzunun sürüm sayfasına göre 10 Aralık 2026'daki durum (V-12):

| Sürüm | Aşama | Ömür sonu |
|---|---|---|
| 3.11 | Güvenlik düzeltmesi | 2027-10 (planlanan) |
| 3.12 | Güvenlik düzeltmesi | 2028-10 (planlanan) |
| 3.13 | Güvenlik düzeltmesi | 2029-10 (planlanan) |
| 3.14 | Hata düzeltmesi | 2030-10 (planlanan) |
| 3.15 | Hata düzeltmesi | 2031-10 (planlanan) |

3.10'un ömrü 2026-10-01'de bitmiştir. v0.1'in matrisi, etkin biçimde hata düzeltmesi alan iki sürümü (3.14 ve 3.15) içermiyordu.

## Karar

`requires-python = ">=3.11"`. CI matrisi 3.11, 3.12, 3.13, 3.14 ve 3.15'tir; Linux her sürümde, Windows ve macOS en düşük ve en yüksek sürümde koşar. Bir sürüm ömrünü tamamladığında sonraki küçük sürümde destekten çıkarılır ve değişiklik kaydına yazılır.

## Sonuçlar

- SDK çekirdeğinin 3.12 ya da sonrasına özgü bir gereksinimi bu sürümde belirlenmemiştir.
- 3.11'in ömrü 2027-10'da biter. SDK'nın 1.0 sürümü o tarihten sonra çıkarsa taban 3.12'ye yükseltilir.
- Matris bir iddiadır ve yalnızca CI'da gerçekten koşunca geçerlidir ([SSS-REL-002](../standards/04_release_security.md)). Bu paketin prototipleri yalnızca Python 3.12.1'de koşturulmuştur ([VERIFICATION.md](../VERIFICATION.md)).
- Hedef kütüphaneler (Uncertis, Kozmos) daha eski bir tabanı destekliyorsa M1 shim'i o tabanda da çalışmalıdır; prototip shim, çalışma zamanında değerlendirilen `tuple[str, str | None, ...]` tip takma adını içerdiği için bu hâliyle daha eski sürümlerde çalışmaz ve hedef tabana göre uyarlanması gerekir. Shim yalnızca 3.12.1'de sınanmıştır.

## Kabul testi

CI matrisindeki her hücre yeşildir ya da gerekçesiyle dışlanmıştır; `requires-python` değeri matrisin en düşük sürümüne eşittir.

## Kabul (13 Aralık 2026)

Depo sahibi bu kararı 13 Aralık 2026'da kabul etti. Kabul testi aynı gün sağlandı: `requires-python = ">=3.11"` ve CI koşusu 49120694171'de (commit `98c56cf`) Linux 3.11–3.15, Windows 3.11 ve 3.15, macOS 3.11 ve 3.15 hücrelerinin hepsi yeşildi. "Prototipler yalnızca 3.12.1'de koşturulmuştur" cümlesi yazıldığı günün durumunu anlatır.
