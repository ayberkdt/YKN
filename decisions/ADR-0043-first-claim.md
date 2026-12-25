# ADR-0043: İlk iddiaya giden yol

Durum: Kabul edildi (2026-12-25; 2026-12-24'te önerildi ve uygulandı) · Tarih: 2026-12-24 · Karar sahibi: depo sahibi

## Bağlam

YKN'yi ilk kez kullanan biri, tek bir sonucun gösterildiğini görmek için dört kavramı öğrenmek ve üç dosya yazmak zorundaydı: `[tool.ykn]` tablosu, yöntemi ve iddiayı taşıyan `*.method.json`, `ykn_claim` işaretli ve koştuğu değerleri `observe` ile bildiren test. Sonra dört komut geliyordu (`init`, eklentiyle `pytest`, `catalog build`, `evidence audit`). Çıktı `SE4003` gibi kodlarla konuşuyordu.

Boş bir projeyle deneme bunun dışında şunları gösterdi:

| Durum | Eski sonuç |
|---|---|
| Paket kökte duruyor (`src/` yok) | `init` bütün projeyi kaynak sayıyor, test işlevleri bildirilmemiş yöntem olarak listeleniyordu |
| Hiçbir iddia yok | `ykn doctor` "all checks pass" diyordu |
| Beklenen değer yanlış yazılıp düzeltildi | İddia `review_required` kalıyordu ([ADR-0028](ADR-0028-log-checkpoints.md), 3. madde) |
| `pip install .` ile kurulu eski kopya | Test eski kodu sınıyor, kayıt yeni kaynağın adına yazılıyordu ([SSS-PRV-006](../provenance/04_evidence.md)) |
| İddia, modülün `__all__` listesinde olmayan bir işlev hakkında | Kayıt yazılmıyor, ileti `missing required field 'backend'` diyordu ([ADR-0041](ADR-0041-claims-name-their-cases.md), 6. madde) |

## Karar

1. **`ykn start [İŞLEV]` ilk iddiayı ve testini yazar.** Üç şey sorar: sonuç hakkında ne doğru olmalı (bir cümle), hangi girdiler için gösterilecek, ne kadar yakın olmalı. Yanıtlardan bir iddia dosyası, bir test dosyası ve `pyproject.toml` içinde eksik olan ayarları üretir. Yanıtlar seçenek olarak da verilebilir (`--says`, `--for`, `--within`); uçbirim yoksa komut soru sormaz, eksik seçeneği söyler. İşlev adı verilmezse sayısal iş yapan, karşılaştırılabilir bir sonuç döndüren (metin, üreteç ya da hiçbir şey değil), az girdili ve üzerine en çok işlev dayanan beş aday listelenir.

2. **Kod değişmez, dosya üzerine yazılmaz.** Yöntem kodun yanındaki dosyada bildirilir ([ADR-0041](ADR-0041-claims-name-their-cases.md), 6. madde). Var olan bir dosya ya da iddia adı komutu durdurur. `pyproject.toml` içinde yalnızca eksik anahtarlar eklenir; sonuç yeniden okunur ve başka bir şeyin değişmediği denetlenir. `--dry-run` dosyaları yazmadan gösterir.

3. **Beklenen değer boş bırakılır.** Yerinde `...` durur ve test o ana kadar atlanır. Değeri koddan almak kodun kendisine eşit olduğunu gösterirdi. Test dosyasının başındaki not, değerin kitaptan, elle hesaptan, başka bir programdan ya da ölçümden gelmesini ve kaynağının yazılmasını ister.

4. **İddia bütün girdileri adlandırır.** Verilen değerlerin her birleşimi bir durumdur. Varsayılanında bırakılan girdi de iddiaya yazılır: sayı ve metin olduğu gibi, `MU_EARTH` gibi bir sabit adıyla. Varsayılan sonradan değişirse iddia eski değeri söylemeyi sürdürür.

5. **Aralık verilemez.** `7000-8000` ya da `0..1` yazan kullanıcıya testin yalnızca koştuğu değerleri gösterdiği söylenir ve değerlerin listelenmesi istenir ([SSS-PRV-006](../provenance/04_evidence.md)).

6. **Tolerans bağıldır ve iddianın cümlesinde durur.** Üretilen test `pytest.approx(expected, rel=…, abs=0)` yazar. `abs` verilmeseydi pytest 1e-12'lik mutlak bir pay eklerdi; SI birimiyle 6,67e-11 olan kütle çekim sabitinde bu, istenen 1e-6 yerine %1,5 demektir.

7. **Durumun adı beklenen değeri taşımaz.** Testin tablosu girdiden beklenen değere bir sözlüktür; değer düzeltilince pytest'in verdiği ad değişmez ve düzeltme eski başarısızlığı kapatır.

8. **`ykn test` koşar ve söyler.** İşaretli testleri ayrı bir süreçte, projenin kaynak kökleri önde olacak şekilde koşar, kataloğu yeniler, denetler. Çıktı üç bölümdür: gösterilen, henüz gösterilmeyen, aleyhine bir şey olan. Her iddia kendi cümlesiyle ve durumlarıyla yazılır; gösterilmeyenin yanında planın ilk adımı durur. Çıkış kodu, bir test kaldığında, bir iddianın aleyhine kayıt olduğunda ya da dosyalarda bir yanlış bulunduğunda 1'dir; `--strict` henüz gösterilmemiş iddiada da 1 verir. `--` sonrası pytest'e geçer.

9. **Yeni proje güvenli ayarla başlar.** `start` ve `init` tabloyu ilk kez yazdığında `static-dependencies = true` ekler. Ayar varsayılan olarak yalnızca eski kanıtı bayatlattığı için kapalıdır; yeni projede eski kanıt yoktur. Böylece çağrılan bir yardımcı ya da kullanılan bir sabit değiştiğinde de kayıt bayatlar.

10. **Komutlar başlangıcı gösterir.** `ykn` ve `ykn --help` ilk dört komutla açılır. `ykn doctor` iddia yokken uyarır ve `ykn start` önerir. Yanlış yazılan ada en yakın adlar önerilir.

11. **YKN bu yolu kendisi için de kullanır.** Çalışmaları yargılayan on bir sayısal işlevin iddiası `ykn start` ile kuruldu; beklenen değerleri tablolardan, elle hesaptan ve SciPy'den geldi. CI her değişiklikte `ykn test --strict` koşar. `__all__` kusurunu bu deneme buldu.

Kaynak köklerinin nasıl tahmin edildiği ve paket olan kökün neden adını koruduğu [katalog belgesindedir](../provenance/03_registry.md).

## Reddedilen seçenekler

- **Beklenen değeri kodun bugünkü çıktısıyla doldurmak** (altın değer testi). Yeşil bir işaret verir ve hiçbir şey göstermez.
- **İşlevin üstüne dekoratör yazmak.** Kullanıcının dosyasını değiştirir ve paketini çalışma zamanında YKN'ye bağlar.
- **Türden özellik testi üretmek.** Hypothesis'in `ghostwriter` aracı bunu yapıyor ([ADR-0031](ADR-0031-test-skeletons.md)). İlk iddia için gereken, türün değil kullanıcının bildiği bir doğrudur.
- **Ayarları tek tek soran bir sihirbaz.** Yeni gelen bu soruların yanıtını henüz bilemez; ayarlar yerleşimden okunur.
- **`ykn test` yerine yalnızca `pytest`.** Kurulu kopya sorunu ve sonucun okunması kullanıcıya kalırdı. `pytest --ykn-evidence` yine çalışır.

## Kapsam dışı ve açık kalanlar (`pending`)

- Gerçek bir yeni kullanıcı denemedi. Akış, bu kararı yazan ajanın kurduğu projelerde ve bir sözde uçbirimde sınandı.
- Yöntem (metot) için nesneyi kullanıcı kurar; testte `subject = ...` durur. Eşzamansız işlev, özellik (property) ve girdisiz işlev reddedilir.
- Tek iddia tek bağıl tolerans alır. Beklenen değeri 0 olan durum için `abs` elle yazılır; test dosyası bunu söyler.
- İddia dosyasını sonradan değiştiren bir komut yoktur; dosya elle düzenlenir.

## Geri alma

İki komut var olan parçaları kullanır ve kendi biçimi olan bir dosya üretmez. `ykn.evidence.first_claim`, `ykn.catalog.signatures`, `ykn.adapters.pytest_run` ve `ykn.reporting.progress` silindiğinde yazılmış iddialar ve testler çalışmayı sürdürür.

## Sonuçlar

- İlk iddia için yazılan: bir cümle, girdiler ve beklenen değerler. Komut sayısı dörtten ikiye indi.
- Kanıt: `tests/unit/test_first_claim.py`, `tests/unit/test_signatures.py`, `tests/integration/test_start_and_test.py` (gerçek süreçlerle, yanlış formülün yakalanması dahil). Rehber: [adoption/00_first_steps.md](../adoption/00_first_steps.md); içindeki komutları ve çıktıları bir test yeniden üretir.
