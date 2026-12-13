# ADR-0010 Yerel araştırma belleği

Durum — Kullanıcının Rust ve Uncertis seçimiyle uygulamada, 12 Aralık 2026.

Özgün Scientific Memory Infrastructure Master Blueprint WP00–WP15 için
`native/` altında Cargo çalışma alanı ve ayrı `ykn-workspace` dağıtımı kullanılır.
ADR-0008 ve ADR-0009'un önerdiği düz dosya ve Python yolu mevcut YKN notları
için korunur. Yeni çalışma alanında yetkili kayıt sürümlü SQLite işlemidir.
Dosyalar içe aktarım kaynağıdır. İlk pilot Uncertis'tir. Eski önerinin
darboğaz koşulunu kullanıcı mimari tercihi değiştirdi. Performans üstünlüğü
iddiası için karşılaştırmalı ölçüm hâlâ gerekir.

Rust 1.91.1, PyO3 ve maturin ile CPython 3.11+ abi3. Windows x64 yerel hedef,
Linux x64 ve macOS arm64 taşınabilirlik hedefleri. Python SDK'nın kurulumu
Rust gerektirmez. Çağrı başına sahipli JSON, toplu işlem ve Rust içinde
GIL'den ayrılma tercih edilir. ABI sınırından ham işaretçi geçirilmez.

Bağımlılıklar Cargo.lock ile sabitlenir. serde ve serde_json şema, sha2 içerik
özeti, unicode-normalization NFC, thiserror hata türleri, rusqlite ve gömülü
SQLite işlemler, tempfile atomik dosya yayını, PyO3 bağlayıcı içindir.
Gömülü SQLite sürüm güncellemelerini takip etmek ve hedef başına derlemek gerekir.
Ağ servisi ve harici veritabanı yoktur. Geri dönüşte veriler taşınabilir
dışa aktarımdan okunur, Python SDK ve metin notları tek başına kullanılabilir.

## ADR-0008 ve ADR-0009 ile ilişki

Bu karar ADR-0009'un önerisini yalnızca `native/` çalışma alanı için geçersiz
kılar; `ykn.memory` ve not dosyaları için ADR-0008 ve ADR-0009 geçerli kalır.
ADR-0009'un kabul testi yerel dile geçişte dört kayıt ister. 13 Aralık 2026
denetimindeki durumları:

| Kayıt | Durum |
|---|---|
| Gerçek notlarla ölçülen süre ve hedef | Yok. `benchmarks/workspace.py` sentetik yük ölçer; WP10–11 `pending` |
| Darboğazın Python döngüsünde olduğunu gösteren profil | Yok |
| Denenmiş Python çözümü | `ykn.memory` (dizin, arama, bağlam paketi) var; aynı iş yükünde karşılaştırılmadı |
| Python başvurusuna karşı fark testi | Kısmi: karar mantığı için `native/tests` içinde karşılaştırma var; kapsam, bayatlama ve belirteç tahmini için yok |

Kayıtlar eksik olduğu için geçiş ADR-0009'a göre değil, depo sahibinin mimari
tercihiyle yapılmıştır; bu ADR'nin `Kabul edildi` durumuna geçmesi o tercihin
yazılı onayını ve yukarıdaki fark testlerinin tamamlanmasını bekler.

**Yetki kuralı.** Not dosyaları `ykn.memory` için yetkili kaynaktır. Çalışma
alanında yetkili kayıt SQLite işlemidir ve dosyalar yalnızca içe aktarım
kaynağıdır; aktarım tek yönlüdür. Aynı not iki tarafta düzenlenirse hangisinin
geçerli olduğu kararı bu ADR'de verilmemiştir. Bugünkü davranış: dosya aynı
sürüm numarasıyla değiştirilirse çalışma alanı yeniden içe aktarılana kadar eski
kaydı kullanır; yeniden içe aktarımda `conflicting note revision` hatası verilir
(`native/python/ykn_workspace/api.py`). `ykn memory drift STORE NOTLAR...`
bu ayrışmayı içe aktarım beklemeden ve hiçbir şey yazmadan raporlar: içe
aktarılmamış (`missing`), başlığı farklı (`conflicting`) ve dosyası olmayan
(`workspace_only`) sürümler (`native/tests/test_drift.py`).
`ykn memory sync STORE NOTLAR... [--stage]` (13 Aralık 2026) aynı raporu alır
ve yalnızca `missing` sürümleri öneri kuyruğuna koyar; kabul `review` ile bir
kişiye kalır. `conflicting` sürümler kuyruğa alınmaz (sürüm değişmez, dosyaya
yeni `rev` gerekir), `workspace_only` sürümler silinmez, raporlanır. Yön yine
dosyadan çalışma alanınadır.
