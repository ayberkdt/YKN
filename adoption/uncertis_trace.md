# Uncertis'te yürütme izi ve etki pilotu

13 Aralık 2026 · ROADMAP P4.2 (G4) ve P7.1 · [Uncertis pilotu](uncertis.md)

İz ve etki çözümlemesi şimdiye kadar yalnızca aynı ajanların yazdığı
oyuncak çizgelerde sınanmıştı. Bu pilot ikisini gerçek bir Uncertis
hesabında koşar. Uncertis ağacı yalnızca okunur; betik onu geçici bir
dizine kopyalar ve her şeyi kopyada çalıştırır.

## Ne koşuldu

Hesap, Uncertis'in kendi doğruluk testidir
(`tests/test_aerospace_orbit_uncertainty.py`,
`test_mean_error_after_long_propagation`): nominal durum, yarı büyük eksen
gradyanı, 41 doğru noktalı yönlü başvuru, onun Cholesky çarpanı, 150
noktalı yörünge kuralı, 137 noktalı pozitif yedinci derece kural, 61 doğru
noktalı denetim kuralı ve üç Mahalanobis hatası. Pilotun yedi yönteminden
beşi doğrudan çağrılır. Hesap bir kez düz, bir kez her adımı
`ScientificSession` üzerinden yazılmış olarak koşar.

```text
python benchmarks/uncertis_trace.py --uncertis <Uncertis kökü> --work <boş dizin> \
    --catalog full --repeats 21 --edits all --output benchmarks/uncertis_trace_20261213.json
```

Çıkış kodu 0. Ham sonuç [uncertis_trace_20261213.json](../benchmarks/uncertis_trace_20261213.json).
Makine: Windows 11 (10.0.26300), Intel64 Family 6 Model 158, 12 mantıksal
çekirdek, Python 3.12.1. YKN ağacı `18076c6` üzerindedir. Katalog
`ykn.catalog.build` ile bütün kaynak köklerinden 52,1 saniyede kuruldu.
Yedi yöntem içerir ve özeti depodaki Uncertis kataloğuyla aynıdır
(`sha256:a4d22f1d…`).

## İz ölçümleri

| Ölçüm | Sonuç |
|---|---|
| Bit eşitliği | 7/7 çıktı; iki koşunun özeti aynı (`sha256:0c14ed10…`) |
| Kod değişimi | Düz akış 27 satır, izli akış 63 satır. 17 satır korundu, 46 satır yeni ya da değişti, düz akıştan 10 satır değişti |
| Deyim ve çağrı | 17 → 22 deyim; 8 `apply`, 2 `input`, 1 `output` çağrısı; 3 uyarlayıcı `lambda` |
| İşlem ve olay | 10 işlem, 2 girdi, 7 çıktı, 4 sınır olayı (dördü de `opaque_call`) |
| Uygulama bağı | 10 işlemden 4'ü katalogdaki uygulama simgesine bağlandı. `lambda` ile sarılan gradyan ve pilot yardımcıları bağlanamadı |
| `trace_complete` | 7 çıktının hiçbirinde doğru değil. Nedenler `not_in_catalog`, `opaque_call`, `purity_undeclared`. `executed` kapsamında yalnızca `opaque_call` |
| Ek yük (21 tekrar) | Medyan düz 0,352 s, izli 0,347 s (−%1,3), izli ve soy raporu 0,364 s (+%3,6). Tekrarlar 0,26–0,73 s arasında; fark bu makinede gürültüden ayrılmıyor |

Satırlar `ruff format` sonrası boş ve yorum olmayan fiziksel satırlardır.
`difflib` eşleşmesiyle sayılır (`usability`). Kayıtlı katalogda hiçbir
Uncertis yöntemi `pure: true` bildirmez. Bu yüzden her çıktının soyuna
önceki işlemler olası yöntem olarak eklenir. Örneğin `isotropic` 2 kesin,
4 olası yönteme dayanır; `executed` kapsamında 7 yöntem vardır.
Yöntemlerin tümü varsayımsal olarak saf bildirildiğinde olası yöntemler
sıfıra iner. Çıktı soyu 2–6 yöntem ve 2–6 işlem kalır, `executed` 7 yöntem
ve 10 işlem gösterir. Yalnızca `opaque_call` nedeni kalır.

`opaque_call` yapısaldır. Uncertis dönüşümleri yayıcıyı geri çağrı olarak
alır ve oturum geri çağrının içini görmez. Bir kütüphane yönteminin kendi
içinde çağırdığı başka katalog yöntemleri de izde görünmez. Yalnızca ölçüm
için `sys.setprofile` ile sayıldığında `orbital_cubature_transform` dört
katalog yöntemini içeriden çağırır (`hidden_calls`). Her yedi çıktının
raporunda, gerçekte çalışmış olan `directional_gaussian_rule` ya da
`positive_gaussian_rule` eksiktir. Varsayımsal saf katalogda da durum
değişmez.

## Etki pilotu

Kopyada geçmiş ya da yedek sürüm yoktu. Diskteki tek ikinci kopya
(`ykn-uncertis-*`, 12 Aralık) ilgili üç kaynak dosyada bayt bayt aynıydı.
Bu yüzden kopya üzerinde 11 tek işlevlik düzenleme tek tek uygulandı
(`EDITS`). Gerçek etki yeniden yürütmeyle belirlendi. Çıktının herhangi bir
biti değişirse çıktı etkilenmiş sayıldı. Kayıtlı testin sonucu değişirse
iddia etkilenmiş sayıldı. YKN kararı katalog, kanıt günlüğü ve izli koşudan
kurulan çizgede (64 düğüm, 138 kenar, `graph_complete: false`) verildi.
Değişiklik olayları iki yoldan türetildi. `revision` yolunda konu
revizyonu değişen her yöntem için olay üretildi. `symbol` yolunda
düzenlenen işlev için AST özetiyle tek bir `code_changed` olayı üretildi.

| Düzenleme | Değişen çıktılar (bit) | Değişen test | `revision` olayları | `symbol` hedefi çizgede |
|---|---|---|---|---|
| E01 gradyanda `fsum` → `sum` | yok | yok | 1 | evet |
| E02 `line_points` 15 → 17 | directional, error_directional | 2 iddia | 1 | evet |
| E03 Gauss-Hermite Newton toleransı | directional, error_directional | yok | 1 | hayır |
| E04 Householder işaret kuralı | yok | yok | 1 | hayır |
| E05 yönlü yerleştirmede `sum` | yok | yok | 1 | hayır |
| E06 yedinci derece ağırlıkta ters çarpım | larger | yok | 3 | hayır |
| E07 yalnızca belge dizesi | yok | yok | 4 | evet |
| E08 `_moments` yeniden gruplama | 7 çıktının tümü | yok | 5 | hayır |
| E09 Cholesky'de ters pivotla çarpım | üç hata çıktısı | yok | 5 | hayır |
| E10 Kepler yayıcısı toleransı | isotropic, error_isotropic | yok | 2 | hayır |
| E11 yalnızca yorum (denetim) | yok | yok | 0 | evet, etkisiz |

Çıktılarda toplam 17 gerçek etkilenme ve 60 etkilenmeme vardı.

| Yol ve görünüm | Yakalanan | Kaçırılan | Yanlış alarm | Doğru sessiz |
|---|---|---|---|---|
| `revision`, yeniden doğrulama gereken durum | 17 | 0 | 53 | 7 |
| `revision`, olayın kenarlarla eriştiği | 17 | 0 | 49 | 11 |
| `symbol`, olayın kenarlarla eriştiği | 2 | 15 | 16 | 44 |

`graph_complete: false` ve 34 eksik düğüm nedeniyle etkili bir olay her
sonucu `unknown` ya da daha kötü yapar. Bu yüzden "yeniden doğrulama
gerekir" görünümü hepsi ya da hiçbiri biçiminde çalışır. Ayrım gösteren
yalnızca E11'dir. Kaçırma sıfırdır ama yanlış alarm oranı 53/60'tır.
`revision` yolu kaçırmadı, çünkü Uncertis sözleşmeleri yardımcı dosyaları
`x_dependency_files` olarak listeler. Kaçırmayı önleyen bu listedir, iz
değildir. Yalnızca izden ve işlev adından gelen `symbol` yolu 17 gerçek
etkilenmenin 15'ini kaçırdı. Özel yardımcılar (`_gauss_hermite`,
`_rule7_stored`, `_moments`), `cholesky_semidefinite` ve testteki yayıcı
çizgede düğüm değildir. E07'de belge dizesi AST özetine girdiği için dört
yöntemin revizyonu değişti ve 7 çıktının tümü işaretlendi; hiçbir bit
değişmedi.

İddialar için 11 iddiadan 9'unda ölçüt vardı. `collision_validation`
testsizdir; `real_cartesian_derivatives` Lean olmadığı için atlandı.
Yalnızca E02 iki test sonucunu değiştirdi. `revision` erişim görünümünde
2 yakalanan, 0 kaçırılan, 40 yanlış alarm, 57 doğru sessiz var. `symbol`
için bu sayılar 2, 0, 3, 94. Taban çizgisinde 10 kanıt kaydının 10'u da
güncel YKN ile `stale` çıkıyor. Bağımlılık dosyaları 12 Aralık kopyasıyla
aynı olduğundan olası neden, kayıtlardan sonra gelen `0041783`
commit'inin konu revizyonu hesabını değiştirmesidir; bu doğrulanmadı.
Bu yüzden her iddia düzenlemeden önce de `unsupported` durumdadır. İddialar
için "yeniden doğrulama gerekir" görünümü bilgi taşımaz.

## Sınırlar

- Düzenlemeleri, ölçümü yapan ajan seçti. Gerçek etki yeniden yürütmeyle
  bulundu, ama düzenleme kümesi bağımsız değildir ve gerçek bir sürüm
  geçmişinden gelmez.
- Bit düzeyindeki ölçüt 2e-16 göreli farkı da etki sayar. İddialar için
  ölçüt yalnızca geçti ve kaldı bilgisidir.
- Tek iş akışı ve tek makine vardır. Zaman ölçümü gürültülüdür.
- Erişim görünümü kesin olmayan `may_compute` kenarlarını da izler. Yalnızca
  kesin kenarlarla erişim ayrıca ölçülmedi.
- Saf katalog varsayımsaldır; Uncertis saflık bildirmez.
- `src/ykn/tracing` bu sırada başka bir ajan tarafından değiştiriliyor.
  Sayılar `18076c6` üzerindeki koda aittir.
- Uncertis yokken testin atlanma yolu bu makinede koşturulmadı.

Durum: bit eşitliği `verified in scope` (bu iş akışı ve bu makine). İz ve
etki çözümlemesinin gerçek kodda yararı `not validated`.

## P4 durdurma ölçütü

ROADMAP'teki satır "P4.2'de açık çizge kurmak gerçek bir hesapta
kullanılamayacak kadar zahmetli" der. ROADMAP, eşiklerin iş paketi
başlamadan önce sayıyla yazılmasını ister. Bu satır için yazılmış bir eşik
yok. Sonuç görüldükten sonra eşik koymak aynı kurala aykırıdır. Bu nedenle
karar **verilemez** (undecided). Eşik sonradan, depo sahibince
[ADR-0012](../decisions/ADR-0012-p4-stop-threshold.md) ile yazıldı ve yalnızca
bağımsız, önceden kaydedilmiş bir ölçüme uygulanır; bu pilot o koşulu
sağlamaz.

Ölçütün iki yönündeki kanıtlar:

- Kurulabilirlik: Çizge kuruldu ve çıktılar bit düzeyinde aynı kaldı. Ek
  yük bu makinede ölçülemeyecek kadar küçük. Bedeli satırların iki katından
  fazlası oldu: 63 satırın 46'sı yeni ya da değişti, 3 uyarlayıcı `lambda`
  gerekti.
- Yarar: Gerçek kodda iz hiçbir çıktıda eksiksiz olmadı. Geri çağrı kullanan
  API'de `opaque_call` kaçınılmazdır. Kütüphane içi çağrılar görünmez.
  Çıktı soyunun `executed` kapsamından dar olması, Uncertis'in vermediği
  saflık bildirimine bağlıdır. Etki çözümlemesinde kaçırmayı önleyen, el ile
  yazılmış bağımlılık dosyası listeleriydi; yalnızca düzenlenen işlevi
  adlandıran olaylar 17 etkilenmenin 15'ini kaçırdı.

## Durağan çağrı kapanışı ile yeniden ölçüm

Yukarıdaki etki pilotunda kaçırmayı önleyen, el ile yazılmış
`x_dependency_files` listeleriydi. `ykn.catalog.calls` bu listelerin yerine
uygulamanın çağırdığı proje kodunu kaynaktan durağan olarak çıkarır
([kanıt modeli](../provenance/04_evidence.md), `static-dependencies`).
Aynı 11 düzenleme aynı yeniden yürütme ölçütüyle bir kez daha koşuldu:

```text
python benchmarks/uncertis_trace.py --uncertis <Uncertis kökü> --work <boş dizin> \
    --catalog full --repeats 21 --edits all --dependencies both \
    --output benchmarks/uncertis_trace_static_20261213.json
```

Çıkış kodu 0, 7/7 çıktı bit düzeyinde aynı, düz koşunun özeti önceki
koşuyla aynı (`sha256:0c14ed10…`). Ham sonuç
[uncertis_trace_static_20261213.json](../benchmarks/uncertis_trace_static_20261213.json).
YKN ağacı `512085e`, makine ve Python önceki koşuyla aynı. Uncertis'in
okunan dosyaları önceki koşuyla bayt bayt aynı, ama katalog özeti farklı
(`sha256:e710cf06…`; depodaki katalogla da aynı değil). Arada katalog,
soy ve iz kodu değişti (`b9f8870`, `40f7172` ve birleştirme `7351929`).
Bu yüzden el ile yazılmış listelerin sayıları da bu koşuda yeniden ölçüldü
ve karşılaştırma yalnızca bu koşunun içinde yapılır. Önceki tablodan farkı:
`reference` çıktısı artık E02–E05 ve E07'de de erişiliyor; `revision`
erişim görünümünde yanlış alarm 49'dan 53'e, `symbol` için 16'dan 18'e çıktı.

Durağan değişkenler aynı yeniden yürütme sonucunu kullanır. Katalog
girdilerinden `x_dependency_files` bellekte silinir (kopyadaki sözleşme
dosyaları değişmez) ve her kopyanın kaynak kökünden (`src`) bir çağrı
dizini kurulur. `static_revision` yolunda, kapanışlı konu revizyonu değişen
her yöntem için olay üretilir. `static_symbol` yolunda önceki `symbol` olayı,
yardımcıların `implementation` düğümü olduğu çizgede çözümlenir (92 düğüm,
182 kenar, 78 `calls` kenarı, bunların 15'i kesin değil). Dizin ve çizge
4,6 saniyede kuruldu.

Kapanışlar: yedi yöntemin kapanışında 1 ile 45 arasında üye var. Hiçbiri
sınıra takılmadı. Düzenlenen yardımcıların tümü ilgili kapanışlarda:
örneğin `directional_cubature_transform` 42 üyeyle `_gauss_hermite`,
`_complement_basis`, `_place`, `_rule7_stored`, `_moments` ve
`cholesky_semidefinite` yardımcılarını içerir. Önceki bölümde `sys.setprofile`
ile görülen iç çağrılar (`directional_gaussian_rule`,
`positive_gaussian_rule`) da durağan olarak görünür. Dört yöntem
(`directional_cubature_transform`, `orbital_cubature_transform`,
`positive_cubature_transform`, `positive_cubature_expectation`) tek bir
gerekçeyle eksik kalır: yayıcı parametreyle gelir (`call through parameter
f`, `g`). Üç yöntem eksiksizdir. `semi_major_axis_gradient` dışındaki altı
kapanışta 4 kesin olmayan üye vardır: `rule.weights` yüklemesi, ilgisiz üç
sınıftaki `weights` özelliğine (`property`) ad eşlemesiyle bağlanır, biri
de bu özelliğin yardımcısıdır. Kaynakta `PositiveRule` ve `DirectionalRule`
için `weights` bir dataclass alanıdır; bu dört üye yanlış üyedir ve yalnızca
fazladan bayatlamaya yol açabilir.

Çıktılarda 17 gerçek etkilenme ve 60 etkilenmeme vardır (önceki koşuyla
aynı yeniden yürütme sonucu). Bu tablodaki bütün satırlar aynı koşudandır.

| Yol | Görünüm | Yakalanan | Kaçırılan | Yanlış alarm | Doğru sessiz |
|---|---|---|---|---|---|
| `revision`, el ile listeler | erişim | 17 | 0 | 53 | 7 |
| `static_revision`, listesiz | erişim | 15 | 2 | 47 | 13 |
| `symbol`, listeli çizge | erişim | 2 | 15 | 18 | 42 |
| `static_symbol`, kapanışlı çizge | erişim | 15 | 2 | 47 | 13 |
| `revision`, el ile listeler | yeniden doğrulama | 17 | 0 | 53 | 7 |
| `static_revision`, listesiz | yeniden doğrulama | 15 | 2 | 48 | 12 |
| `static_symbol`, kapanışlı çizge | yeniden doğrulama | 17 | 0 | 53 | 7 |

İddialarda (erişim görünümü) sayılar `revision` için 2, 0, 40, 57;
`static_revision` ve `static_symbol` için 2, 0, 39, 58; `symbol` için
2, 0, 3, 94.

Ne değişti:

- Yalnızca düzenlenen işlevi adlandıran olay artık özel yardımcılara
  ulaşır. `symbol` yolunda kaçırılan 15 etkilenmenin 13'ü yakalandı (E03,
  E06, E08, E09). Olayın hedefi E10 dışındaki her düzenlemede çizgededir.
- El ile liste olmadan revizyon yolu 17 etkilenmenin 15'ini yakaladı ve 6
  yanlış alarmı daha az üretti. E07'de (yalnızca belge dizesi) 4 yerine 1
  yöntemin revizyonu değişti. E01'de `orbital_cubature_transform` da
  değişti, çünkü `semi_major_axis_gradient` işlevini doğrudan çağırır.
- Yanlış alarm oranı yüksek kalır (47/60). Olaylar yöntem düzeyindedir ve
  çıktının kullandığı yöntemlerden birine ulaşan her olay o çıktıyı
  işaretler. Bit değişmeyen E01, E04, E05 ve E07 düzenlemeleri yine
  işaretlenir.

Kalan kaçırmalar: iki etkilenme, ikisi de E10'dadır (`isotropic`,
`error_isotropic`). E10, testteki `kepler_propagate` işlevini değiştirir. Bu
işlev Uncertis'in kaynak kökünde (`src`) değildir ve yöntemlere `f`
parametresi olarak geçer. Durağan kapanış bunu göremez; yalnızca `call
through parameter f` gerekçesini kaydeder ve yöntemi eksik işaretler.
El ile yazılmış liste test dosyasını `orbital_cubature_transform` ve
`semi_major_axis_gradient` için adlandırdığından E10'u yakaladı. Eksik
işaret yalnızca "yeniden doğrulama" görünümünde iş görür: `static_symbol`
olayı çizgede olmasa da eksik düğümler her sonucu `unknown` yapar. Bu
görünüm her şeyi işaretlediği için ayırt edici değildir.
`static_revision` E10'da hiç olay üretmez, bu yüzden orada da kaçırır.

Sınırlar: önceki bölümün sınırları geçerlidir. Düzenlemeleri ölçümü yapan
ajan seçti ve kapanış koduyla aynı ajan yazdı; düzenleme kümesi kapanışı
sınamak için değil, önceki pilot için seçilmişti. Ad eşlemeli adaylar ve
yerleşik değer kuralı (`{}`, `set()`) sezgiseldir. Dışarıdan yeniden
bağlanan modül adları, operatör aşırı yüklemesi ve kaynak kökü dışındaki
kod görünmez.

Karar: durağan kapanış, kaynak kökündeki yardımcılar için el ile yazılmış
listelerin işini görür. Bu koşuda listesiz revizyon yolu 15/17 yakaladı ve
listeli yoldan az yanlış alarm verdi; `symbol` yolu 2/17'den 15/17'ye çıktı.
Kaynak kökü dışından geri çağrıyla gelen kodu yerine koyamaz (E10). Böyle
kod için `x_dependency_files` gerekli kalır; ikisi birlikte kullanılabilir.
Anahtar varsayılan olarak kapalıdır. Durum: kapanış `implemented`; bu
pilottaki 11 düzenleme için `verified in scope`; genel yararı
`not validated`.

## Sonradan: gizli çağrıların adlandırılması (13 Aralık 2026)

Yukarıdaki ölçümde yedi çıktının hepsinin raporunda `positive_gaussian_rule` (ve altısında `directional_gaussian_rule`) eksikti, çünkü bu yöntemler başka bir yöntemin içinden çağrılıyordu. `ScientificSession(observe_calls=True)` ile aynı iş akışı `benchmarks/uncertis_observe.py --catalog full --repeats 21` komutuyla yeniden koşuldu (çıkış 0; [ham çıktı](../benchmarks/uncertis_observe_20261213.json)):

| Oturum | Eksik yöntemi olan çıktı | Çıktılar bit düzeyinde aynı | Medyan süre |
|---|---|---|---|
| Varsayılan | 7 / 7 | evet | 0,298 s |
| `observe_calls` | 0 / 7 | evet | 0,268 s |

Fark (−%9,8) bu makinede gürültüden ayrılmıyor. Eksiklik ölçütü, pilotun kendi `sys.setprofile` ölçümüdür (`hidden_calls`); YKN'nin gözlemi bu ölçümden ayrı bir yoldan (`sys.monitoring`) yapılır. `trace_complete` değişmedi: `opaque_call` ve saflık bildirimi eksikliği nedenleri sürüyor; gözlem yalnızca hangi yöntemlerin çalıştığını söyler, veri akışını söylemez.

## Yeniden koşuyla doğrulama (13 Aralık 2026)

Öngörü, bir değişikliğin ulaşabileceği her çıktıyı işaretler; düzenlenen 11 işlevin hepsi çalıştığı için dinamik kayıt da bunu daraltamadı. Yeni `dynamic_symbol_rerun` yolu her düzenlemeden sonra iş akışını izle bir kez daha koşar ve çıktı özetlerini düzenlemeden önceki koşuyla karşılaştırır (`ykn.tracing.compare.compare_runs`; ürün komutları `ykn trace diff` ve `python -m ykn.experimental revalidate confirm`). Özeti aynı kalan işaretli çıktı temizlenir; özet yoksa çıktı işaretli kalır.

Tablo: Yeniden koşu, çıktı ve iddia alarmlarının hepsini doğru ayırdı (11 düzenleme, 77 çıktı ve 99 iddia sonucu).

| Yol | Çıktı: yakalanan / gerçek | Çıktı: yanlış alarm | İddia: yanlış alarm |
|---|---|---|---|
| `dynamic_symbol` (öngörü) | 17 / 17 | 53 / 60 | 88 / 97 |
| + yeniden koşu, dataclass özeti yok | 17 / 17 | 32 / 60 | 88 / 97 |
| + yeniden koşu, dataclass özetiyle | 17 / 17 | 0 / 60 | 88 / 97 |
| + iddia testlerinin JUnit karşılaştırması | 17 / 17 | 0 / 60 | 0 / 97 |

İlk yeniden koşuda Uncertis'in dört çıktısı (`PositiveCubatureMoments`, donmuş dataclass) parmak izi almadı ve 44 çıktı `undetermined` kaldı; o ara ölçümün kaydı depoya eklenmedi. Parmak izi artık bütün öznitelikleri bildirilmiş alan olan dataclass'ları kodlar (`ykn.tracing.fingerprint`); başka özniteliği olan örnek yine özetsiz kalır. Üçüncü ölçüm iddiaları da `revalidate confirm` ile aynı işlevden (`confirm_impact`, `parse_junit`) geçirir: Uncertis'in gerçek JUnit çıktısı ürünün ayrıştırıcısıyla okunur. Kaydı [`benchmarks/uncertis_trace_rerun_20261213.json`](../benchmarks/uncertis_trace_rerun_20261213.json): 77 çıktının 77'sinde izli koşunun özet kararı, ayrı bir süreçte koşulan düz iş akışının değer karşılaştırmasıyla aynı (60 değişmedi, 17 değişti). İşaretli 110 iddia sonucunun 88'i temizlendi, 2'si doğrulandı, 20'si testi atlandığı için işaretli kaldı; bu 20 sonucun gerçek etiketi de yok ve puanlanmadı. Temel koşu bit düzeyinde aynı; yeniden koşu düzenleme başına 8,5 ile 15,5 saniye sürdü; toplam süre 640,8 saniye. İkinci ölçümde (yalnızca çıktılar) değerler aynıydı, kaydın üstüne bu ölçüm yazıldı.

Bu sonuç bir öngörü başarımı değildir. Gerçek etki de yeniden yürütmeyle tanımlandığı için (çıktıda değer, iddiada test sonucu) yeniden koşulan yolun yanlış alarmı tanım gereği düşüktür; iddialarda 0/97 bu tanımın doğrudan sonucudur. Ölçülen şey, kaydedilmiş özetin değer karşılaştırmasının yerini tutup tutmadığı, ürün komutunun gerçek bir projenin test çıktısını doğru okuyup okumadığı ve maliyettir. Yanıt yalnızca kaydedilmiş girdi için geçerlidir; aynı düzenleme başka bir girdide çıktıyı değiştirebilir. Düzenlemeleri ölçümü yapan ajan seçti; ADR-0012 eşikleri bu ölçüme uygulanmaz.

## Bağımsız P4.2 ölçümü nasıl koşulur (ADR-0012)

Depo sahibi düzenlemeleri kendisi yazacağını 13 Aralık 2026'da belirtti. Yol:

1. `benchmarks/p42_independent_edits.template.json` dosyasını `benchmarks/p42_independent_edits.json` olarak kopyalayın, `instructions` alanını silin ve 10–20 tek işlevlik düzenleme yazın. Hangi çıktının etkileneceği yazılmaz; gerçek etkilenme yeniden yürütmeyle ölçülür.
2. Dosyayı ölçümden **önce** commit edin. Koşu, commit edilmemiş ya da değiştirilmiş dosyayı reddeder.
3. Ölçümü koşun:

```text
python benchmarks/uncertis_trace.py --uncertis <Uncertis kökü> --work <boş dizin> \
    --catalog full --repeats 21 --dependencies both \
    --edit-file benchmarks/p42_independent_edits.json --output <rapor>.json
```

Rapor `preregistration` (dosyanın commit'i ve SHA-256 özeti) ve `adr_0012` (kaçırma ve yanlış alarm oranları, `meets ADR-0012` ya da `fails ADR-0012`) alanlarını taşır. Değerlendirilen yol `static_revision.flagged.outputs`'tur: kullanıcının liste yazmadığı, eskimiş kanıt kuralının işaretlediği çıktılar. Sonuç ROADMAP'e P4.2 kararı olarak yazılır.

