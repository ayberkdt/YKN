# Mimari karar kayıtları

Aşağıdaki kararlar **Önerildi** durumundadır; tek istisna ADR-0001'in lisans kısmıdır (BSD-3-Clause, sahibi 10 Aralık 2026'da seçti). Her biri v0.1'de açık bırakılmış ya da belgeler arasında çelişen bir noktayı kapatmak için yazılmıştır. Onaylanan karar `Kabul edildi` durumuna geçer; değişen karar düzenlenmez, yeni bir ADR onun yerine geçer ([SSS-DOC-003](../standards/05_docs_governance.md)).

| ADR | Karar | Öneri | Engellediği faz |
|---|---|---|---|
| [0001](ADR-0001-name-and-license.md) | Paket adı ve lisans | Ad `scievidence` olarak kalsın; lisans BSD-3-Clause (kabul edildi) | P0 |
| [0002](ADR-0002-integration-modes.md) | Kütüphaneler SDK'ya nasıl bağlanır | Üç kip; sıfır bağımlılıklı kütüphanede kopyalanan shim | P1 |
| [0003](ADR-0003-catalog-storage.md) | Katalog depoya işlenir mi | İşlenmez; CI'da üretilir, sürümle dağıtılır | P2 |
| [0004](ADR-0004-canonical-json.md) | Özet için kanonik JSON | Kısıtlı profil; JCS iddiası yok | P1 |
| [0005](ADR-0005-python-support.md) | Python destek matrisi | `>=3.11`; CI'da 3.11–3.15 | P0 |
| [0006](ADR-0006-build-backend.md) | Derleme arka ucu ve bağımlılık grupları | setuptools `>=77.0.3`; geliştirme için ekstra | P0 |

P0'a başlamak için 0001, 0005 ve 0006'nın, P1'e başlamak için 0002 ve 0004'ün karara bağlanması gerekir.
