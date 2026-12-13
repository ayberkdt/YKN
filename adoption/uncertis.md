# Uncertis pilotu

12 Aralık 2026 · Yerel kopya · [Rust çalışma alanı](../native/README.md)

Yedi yöntem için yönlü ve pozitif Gauss kübatürü, yörünge belirsizliği
ve yarı büyük eksen gradyanı ele alındı. Katalogdaki yedi yöntemle not
olarak tutulan bir yöntem ayrı kimlikler taşır. 47 kayıt ve 23 içerik nesnesi
bir işlemde kaydedildi. İçlerinde 11 iddia, 10 test kanıtı, iki karar,
üç deneme ve iki açık soru bulunur. İki başarısız deneme korunur.
[Yürütme izi ve etki pilotu](uncertis_trace.md) aynı kütüphanede gerçek bir hesapla ölçüldü.

## Yerel kullanım

Kurulu ortamda depo kökünden PowerShell ile çalıştırılır.

```powershell
$ykn = ".\.venv\binding\Scripts\ykn.exe"
$db = ".ykn/uncertis"
$method = "uncertis.orbital_cubature_transform"
& $ykn memory doctor $db
& $ykn memory discover $db --project uncertis --limit 100
& $ykn memory search $db cubature --project uncertis --limit 5
& $ykn memory resume $db --project uncertis --budget 2000
& $ykn memory ask $db $method --project uncertis --exact --budget 2000
& $ykn memory explain $db "$method#collision_validation" --project uncertis
& $ykn memory impact $db "$method@1" --project uncertis --at 1
& $ykn memory impact $db tests/test_aerospace_orbit_uncertainty.py --file --project uncertis
```

`ask` ve `resume` eksikleri bildirirken çıkış kodu 4 verebilir.
Bağlantıların paketlere eklenmesinden sonra yörünge sorgusunda varsayılan
tahminle 500 birimde 4, 2.000 birimde 17, 8.000 birimde 21 öğe sığdı.
Bu ölçümde 47 kaydın 21'i belleğe yüklendi. Tek iddia açıklamalarında
3–8 kayıt yeterli oldu. Açık sorular ve desteklenmeyen iddia
nedeniyle bağlam yine kısmi. Eski kanıt etkisini sınamak için yalnızca
geri yüklenen geçici kopyada ikinci yöntem revizyonu oluşturuldu.
İlk revizyonun 13 bağımlısı bulundu. Bu işlem hiçbir testi kendiliğinden çalıştırmaz.

Önceki yedek ayrı bir dizine geri yüklendi. SDK `note_store()` görünümünde
dokuz başlık, geliştirme politikasında aynı 11 karar ve dışa aktarımda
aynı manifest özeti elde edildi. Bu geçici kopyada yapay `consumer` projesi,
`uncertis.orbital_cubature_transform@1` için `project="uncertis"` ile
`uses` bağı kurdu. Sorgu kapsamına `consumer` eklenince bağımlı sayısı
14 oldu. Bu sınama gerçek ikinci bir kütüphanede bilimsel doğrulama sağlamaz.

## Kaynak ve kapsam

Uncertis çalışma dosyalarının taban commit'i
`68542c75eebbd4508ad964d0c99ae797b81db27c`. Yerel değişiklikler var.
[Kaynak hazırlama](uncertis_snapshot.py) seçilen 1.109 dosyanın her birini
SHA-256 ile kaydeder. Kopya başka bir projenin Git bilgilerini devralmaması
için depo dışında oluşturulur. Güncel olmayan ya da uyumsuz yerel katalog
kullanılmaz. Pilotun özgün kaynak deposu ve mevcut kanıt dizini değiştirilmez.
Gizli değerlendirme verileri kapsam dışıdır.

Yöntem sözleşmesinde `x_dependency_files` varsa SDK, proje köküne göre
verilmiş en çok 256 dosyanın toplam en çok 32 MiB içeriğini konu özetine
katar. Yardımcı kod, doğrulama kaynağı veya kayıtlı testteki bayt değişimi
eski kanıtı geçersizleştirir. Erişilemeyen ya da güvenli olmayan bir yolda
konu bilinmiyor kabul edilir. Bildirilmemiş geçişli bağımlılıklar saptanamaz.
Python tarafında `GraphBuilder.add_catalog(entries, root=project_root)`
aynı özet kuralını uygular. Dosya düğümlerinin kimliği yola bağlıdır.
İçerik değişince yöntemin konu özeti yenilenir. Bu pilotta 14 ayrı
bağımlılık dosyası ve 11 iddia için eşleşen konu özetleri gözlendi.

## Güncel eşleme denetimi

Aynı kopyanın ayrı bir çalışma alanına aktarımında SDK ve Rust 11 iddia
için aynı geliştirme kararını verdi. 9 iddia desteklendi. `collision_validation`
açık kaldı. `uncertis.semi_major_axis_gradient#real_cartesian_derivatives`
için başarılı pytest kaydında teoremin fiziksel iddiayla eşlemesi yoktu
(`alignment_required`). Rust yayın denetiminde desteklenen iddia sayısı 0/11.
SDK geliştirme raporunda 3.483 hata ve 5 uyarı var. Tam yöntem desteği 0/7.

Keşif yedi sözleşmede 16 aday çifti karşılaştırdı. İki alternatif yöntem
ve beş ortak nicelik bağlantısı önerdi. Bilimsel uygunlukları incelenmedi.
[Ajan ölçümleri](../research/02_experiments.md#uncertis-ajan-deneyleri)
önceki oturumlardan geliyor.

## İlk pilotun sonuçları (V-111, eşleme denetiminden önce)

| Ölçüm | Sonuç |
|---|---|
| Dış kopyada seçili pytest dosyaları | 43 geçti, 0 başarısız, 0 atlandı |
| SDK development | 11 iddiadan 10 destekli, 1 desteksiz. 3.483 hata ve 4 uyarı. Çıkış 1 |
| SDK release | 11 iddianın tamamı desteksiz. 3.495 hata ve 3 uyarı. Çıkış 1 |
| Yöntemin tamamı | Her iki politikada 0/7. Uygulama koşulları açık |
| Rust ve SDK | 11 development kararında eşleşme. Aynı girdileri kullanan uygulama karşılaştırması |
| Yedek ve geri dönüş | 47 kayıt, 23 nesne, aynı 11 açıklama ve aynı sürdürme çıktısı |

**Yayın durumu** `not validated`. `collision_validation` için uygun kanıt yok.
Katalogda 3.483 sınıflandırılmamış simge (SE3003) ve 3 desteklenmeyen
yapı (SE3002) bulunuyor. Yerel test beyanları `self_declared`. Release için
gereken güven düzeyini karşılamıyor. Dış kopyada temiz bir Git ağacı
doğrulanamıyor (SE4011). Her tanı için kaynak kod incelemesi, açık uygulama
koşulları ve bağımsız kanıt gerekiyor. Kapsam hiçbir aşamada genişletilmedi.

## Yeniden üretme

Bu SDK ile Rust wheel'in kurulu olduğu, Uncertis test bağımlılıklarını,
Lean ve Mathlib'i içeren bir ortam kullan. `MATHLIB_PACKAGES` yerel
paket dizinine işaret eder. Kaynak ağacında pilotun gözden geçirilmiş
`science/ykn` dosyaları bulunmalıdır. PowerShell örneğinde kaynak ve
paket yolları makineye göre verilir.

```powershell
$pilot = python -B adoption/uncertis_snapshot.py $UncertisRoot
$oldPath = $env:PYTHONPATH
Push-Location $pilot
try {
    $env:PYTHONPATH = "$pilot\src;$pilot"
    python -B science/ykn/prepare.py
    python -B -m ykn catalog build --json
    python -B -m ykn method find --operation uq.gaussian.rule --include-conditional --json
    python -B -m ykn method show uncertis.orbital_cubature_transform --json
    python -B -m pytest -q tests/test_measurement_directional_cubature.py tests/test_measurement_positive_cubature.py tests/test_aerospace_orbit_uncertainty.py science/ykn/test_orbital_reference.py science/ykn/test_sma_formal.py -p science.ykn.pytest_claims -p ykn.evidence.pytest_plugin --ykn-evidence --tb=short
    python -B -m ykn evidence audit --policy development --json
    python -B -m ykn evidence audit --policy release --json
} finally {
    Pop-Location
    $env:PYTHONPATH = $oldPath
}
python -B adoption/uncertis_workspace.py $pilot .ykn/uncertis-new
```

[Aktarım betiği](uncertis_workspace.py) kaynak dosyalarını, kataloğu, kayıtları
ve içerik özetlerini denetler. Yerel içe aktarıcı incelenmiş bilimsel doğruluk
yetkisi vermez. Aynı girdilerle yeniden deneme aynı işlem sırasını döndürür.
Yeni koşu için yeni dizin seçilir. Yalnızca revizyon 1 ile başlayan bu pilot
kapsanır. `.ykn/uncertis.zip` çalışma alanı arşividir. `.ykn/uncertis-inputs.zip`
kaynak, iki denetim raporu, üretilen katalog ve olayları saklar. Bu dosyalar
yereldir ve Git'e eklenmez.

## İnsan değerlendirmesi için sorular

Aşağıdaki liste kullanım denemesi içindir. Bağımsız yanıt anahtarı, başarı
puanı ve kullanıcı süresi henüz yoktur.

1. Yörünge dönüşümü için hangi iddialar açık?
2. Hangi kanıtlar yarı büyük eksen gradyanı için kullanılabilir?
3. Yönlü kübatür hangi tasarım kararına dayanıyor?
4. Hangi denemeler başarısız oldu ve hangi kaynaklar gerekçelerini açıklıyor?
5. Uzun zaman ufku hakkında ne bilinmiyor?
6. Yörünge yönteminin ilk revizyonuna neler bağlı?
7. Pozitif kübatür beklentisi için kayıtlı test hangi kapsamda?
8. Bir Lean dosyasında hangi teorem konumları saklanıyor?
9. Geliştirme ve yayın kararları neden ayrılıyor?
10. Yarım kalan çalışmayı sürdürmek için önce hangi sorular gözden geçirilmeli?
