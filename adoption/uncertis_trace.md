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
karar **verilemez** (undecided). Karar için önce bir ADR'de sayısal eşik
yazılmalıdır.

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

## Sonradan: gizli çağrıların adlandırılması (13 Aralık 2026)

Yukarıdaki ölçümde yedi çıktının hepsinin raporunda `positive_gaussian_rule` (ve altısında `directional_gaussian_rule`) eksikti, çünkü bu yöntemler başka bir yöntemin içinden çağrılıyordu. `ScientificSession(observe_calls=True)` ile aynı iş akışı `benchmarks/uncertis_observe.py --catalog full --repeats 21` komutuyla yeniden koşuldu (çıkış 0; [ham çıktı](../benchmarks/uncertis_observe_20261213.json)):

| Oturum | Eksik yöntemi olan çıktı | Çıktılar bit düzeyinde aynı | Medyan süre |
|---|---|---|---|
| Varsayılan | 7 / 7 | evet | 0,298 s |
| `observe_calls` | 0 / 7 | evet | 0,268 s |

Fark (−%9,8) bu makinede gürültüden ayrılmıyor. Eksiklik ölçütü, pilotun kendi `sys.setprofile` ölçümüdür (`hidden_calls`); YKN'nin gözlemi bu ölçümden ayrı bir yoldan (`sys.monitoring`) yapılır. `trace_complete` değişmedi: `opaque_call` ve saflık bildirimi eksikliği nedenleri sürüyor; gözlem yalnızca hangi yöntemlerin çalıştığını söyler, veri akışını söylemez.

