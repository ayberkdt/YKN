# ADR-0007: Ürün adı ve kapsamı

Durum: Kabul edildi (ad 2026-12-11, kapsam ve paket adı 2026-12-13) · Tarih: 2026-12-11 · Karar sahibi: depo sahibi

## Karar

Depo sahibi 11 Aralık 2026'da ürünün adını **YKN (You Know Nothing)** olarak belirledi ve GitHub deposunu `ayberkdt/YKN` olarak yeniden adlandırdı.

## Bağlam

Depo "Scientific Software Blueprint" adıyla iki ürün tanımlıyordu: bir standart (SSS) ve bir kanıt SDK'sı. 10 Aralık 2026 tarihli ayrı bir tasarım paketi üçüncü bir ürün önerdi: alan bağımsız, yerel, kalıcı bir araştırma belleği. O paket bu depo okunmadan yazılmıştı; faz adları, ADR numaraları, kimlik biçimleri, enum değerleri ve çıkış kodları depodakilerle çakışıyordu. Sahibi çakışmaların giderilmesini ve gerekirse köklü değişiklik yapılmasını istedi; hedefi "Lean'deki aksiyomatik ilerlemenin benzerini bellek notlarında kurmak" olarak tanımladı.

## Seçenekler

1. Belleği ayrı depo olarak geliştirmek. İki veri modeli ve iki sözlük yaşar; çakışma kalıcı olur.
2. Belleği bu depoya üçüncü katman olarak eklemek ve tek veri modeline bağlamak.
3. Standart ve SDK'yı bırakıp yalnızca belleği sürdürmek. Var olan kanıt ve kapsam modeli ile prototipler boşa gider.

## Öneri

İkinci seçenek. YKN üç katmandan oluşur ve hepsi tek veri modelini kullanır:

| Katman | Soru | Yer |
|---|---|---|
| Bellek | Ne biliyoruz, neye dayanıyor, ne denendi? | `memory/`, `src/ykn/memory/` |
| Kanıt | Bu iddia hangi sürüm ve kapsamda destekleniyor? | `provenance/`, `schemas/` |
| Standart (SSS) | Bilimsel kod nasıl yazılır ve denetlenir? | `standards/` |

Öncelik bellektedir: ilk çalışan parça not denetimidir, çünkü günlük faydayı o üretir. Kanıt SDK'sının dekoratör ve katalog katmanı belleğe kod tarafından veri sağlayan bağdaştırıcıdır.

Paket adı için öneri `ykn`. 11 Aralık 2026'da `pypi.org/pypi/ykn/json` 404 döndürdü; bu, adın alınabileceğini garanti etmez. Belgelerdeki `scievidence` adı bu karar verilene kadar değiştirilmemiştir; [ADR-0001](ADR-0001-name-and-license.md) içindeki ad önerisi bu kararla birlikte yeniden ele alınır.

## Sonuçlar

Tek sözlük, tek kimlik dilbilgisi ve tek enum bloğu kalır; tutarlılık denetleyicisi üç katmanı birlikte denetler. Kapsam büyür: üç katmanın aynı anda ilerletilmesi tek kişi için fazladır, bu yüzden yol haritası bellek fazlarını öne alır ve SDK fazlarını onlara bağlar. Özgün bellek paketinin ölçek odaklı kısımları [ertelenmiştir](../memory/04_deferred.md).

## Kabul testi

`python tools/check_blueprint.py` 0 kusur verir; not türleri, dayanak türleri ve durum değerleri veri modeli, şema ve prototipte aynıdır.

## Kabul (13 Aralık 2026)

Depo sahibi bu kararı 13 Aralık 2026'da kabul etti. Kapsam ve paket adı da kabul edildi. Dağıtım adı `ykn`, yerel çalışma alanının dağıtım adı `ykn-workspace`tır; 13 Aralık 2026'da ikisi de PyPI'de kayıtlı değildi ([ADR-0001](ADR-0001-name-and-license.md)).
