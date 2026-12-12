# Mimari karar kayıtları

[ADR-0011](ADR-0011-linked-workspaces.md) proje sınırlarını, SDK notlarının
ortak kullanımını, kanıt makbuzlarını ve belirteç sayımını tanımlar.

[ADR-0010](ADR-0010-native-workspace.md) Rust çalışma alanı ve Uncertis için uygulanıyor.
Bu alanın depolama ve dil kararı 0008 ve 0009'dan ayrılır. Aşağıdaki tablo ilk önerileri korur.

Aşağıdaki kararlar **Önerildi** durumundadır; iki istisna vardır: ADR-0001'in lisans kısmı (BSD-3-Clause, sahibi 10 Aralık 2026'da seçti) ve ADR-0007'nin ad kısmı (YKN, sahibi 11 Aralık 2026'da belirledi). Her biri v0.1'de açık bırakılmış ya da belgeler arasında çelişen bir noktayı kapatmak için yazılmıştır. Onaylanan karar `Kabul edildi` durumuna geçer; değişen karar düzenlenmez, yeni bir ADR onun yerine geçer ([SSS-DOC-003](../standards/05_docs_governance.md)).

| ADR | Karar | Öneri | Engellediği faz |
|---|---|---|---|
| [0001](ADR-0001-name-and-license.md) | Paket adı ve lisans | Ad `scievidence` olarak kalsın; lisans BSD-3-Clause (kabul edildi) | P0 |
| [0002](ADR-0002-integration-modes.md) | Kütüphaneler SDK'ya nasıl bağlanır | Üç kip; sıfır bağımlılıklı kütüphanede kopyalanan shim | P1 |
| [0003](ADR-0003-catalog-storage.md) | Katalog depoya işlenir mi | İşlenmez; CI'da üretilir, sürümle dağıtılır | P2 |
| [0004](ADR-0004-canonical-json.md) | Özet için kanonik JSON | Kısıtlı profil; JCS iddiası yok | P1 |
| [0005](ADR-0005-python-support.md) | Python destek matrisi | `>=3.11`; CI'da 3.11–3.15 | P0 |
| [0006](ADR-0006-build-backend.md) | Derleme arka ucu ve bağımlılık grupları | setuptools `>=77.0.3`; geliştirme için ekstra | P0 |
| [0007](ADR-0007-product-scope.md) | Ürün adı ve kapsamı | Ad YKN (kabul edildi); üç katman tek veri modelinde, paket adı `ykn` | M0 |
| [0008](ADR-0008-notes-as-files.md) | Notlar nerede yetkilidir | Git'teki dosyalar; SQLite yeniden kurulan dizin | M1 |
| [0009](ADR-0009-python-first.md) | Bellek çekirdeğinin dili | Python; yerel dil yalnızca ölçülen darboğaz için | M1 |

P0'a başlamak için 0001, 0005 ve 0006'nın, P1'e başlamak için 0002 ve 0004'ün karara bağlanması gerekir.
