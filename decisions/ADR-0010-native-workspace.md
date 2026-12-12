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
