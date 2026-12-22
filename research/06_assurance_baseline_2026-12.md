# Güvence yol haritası paketinin taban incelemesi (21 Aralık 2026)

Depo sahibi 20 Aralık 2026'da "YKN Scientific Assurance Roadmap v1.0" paketini verdi ve WP00'dan başlayarak kontrollü uygulama istedi. Paketin istediği ilk çıktı bu taban incelemesidir. Paketin iş paketleri burada SA-WP00–SA-WP10 diye anılır; yerel çalışma alanının WP00–WP15 numaralarıyla ([`native/`](../native/)) karışmasın diye.

Paket depoya girmedi. İçindeki dosyalar veri olarak okundu (SSS-AGT-005); `SHA256SUMS` dosyasındaki bütün özetler eşleşti.

## Taban

Karşılaştırma 76004f8 (`origin/main`, temiz çalışma ağacı) üzerindedir. Python 3.12.1 ile:

| Komut | Sonuç |
|---|---|
| `python -m pytest -q -p no:cacheprovider` | 2562 geçti, 11 atlandı, 369 s, çıkış 0 |
| `ruff check .` ve `ruff format --check .` | çıkış 0 |
| `mypy --strict src` (mypy 2.1.0) | 87 dosya, çıkış 0 |
| `python tools/check_blueprint.py` | 71 belge, 0 kusur, çıkış 0 |

Rust (`cargo test`) ve Lean bu tabanda koşulmadı.

## Paketin gözlemleri ve gerçek kod

Paketin "mevcut durum" belgesi aynı commit'i (76004f8) inceler ve testleri yeniden koşmadığını söyler. Gözlemleri 76004f8 üzerinde yazılan bir karşı örnek betiğiyle sınandı:

| Paketin gözlemi | 76004f8'de yeniden üretim |
|---|---|
| Profil boyutu tam kapsamla kısmi kapsamı karıştırabilir | Doğru, daha ağır: profil (v1) kaydın kapsamına hiç bakmıyordu; kapsamı `out_of_scope` olan tek kayıtla `code_verification` = `met` (A01). Ayrıca senaryo kapsaması iki kaydın birleşimini görmüyordu (A02) |
| NEES deney bağımsızlığını kanıtlamaz | Doğru: aynı örneğin 100 kopyası `verified` (A04) |
| Tek noktalı karşılaştırma tarama sayılmamalı | Doğru: tek duyarlıkta `precision` `verified` (A06) |
| `enclosure` sertifikanın rigorunu denetlemez | Doğru ve zaten belgeli (ADR-0020): biçimsel güvence yalnızca bağımsız incelemeyle `met` |
| `current_validation` izleme değildir | Doğru ve zaten belgeli (ADR-0020) |

Paketin karşı örnek matrisinde olup belgede geçmeyen bir açık daha yeniden üretildi: bağımsızlık ya da ilişki beyanı olmayan bir V&V 20 karşılaştırması `verified` alıyordu (A05).

## İş paketleri

Durum sözcükleri paketin istediği beşlidir: `not started`, `implemented`, `tested in scope`, `externally validated`, `pending`. "Yeniden kullanılabilir" sütunu paketin eşlemesinden ve depo belgelerinden gelir; SA-WP01–SA-WP10 dosyaları 21 Aralık'ta ayrıntılı okunmadı.

SA-WP01–SA-WP10 kararları (ADR-0023–ADR-0031, 22 Aralık 2026) bu dosyalar okunmadan yazıldı: paket o oturumda erişilebilir değildi. Her birinin kapsamı aşağıdaki başlıktan, koddaki karşı örneklerden ve literatürden çıkarıldı. Paketin her iş paketi için istediğiyle karşılaştırma `pending`.

| İş paketi | Konu | Durum | YKN'de yeniden kullanılabilir olan |
|---|---|---|---|
| SA-WP00 | Kapsamlı güvence, yanlış yeşilin önlenmesi | `tested in scope` ([ADR-0021](../decisions/ADR-0021-scoped-assurance.md), önerildi) | Kapsam denetimi, senaryo kapsaması, v1 profili |
| — | Hedefin içindeki karşı örnek (SA-WP01 taban incelemesinde bulundu) | `tested in scope` ([ADR-0022](../decisions/ADR-0022-refuting-failures.md), önerildi) | Kapsam cebiri, `meets` |
| SA-WP01 | Oracle kaynağı ve ortak hata riski | `tested in scope` ([ADR-0023](../decisions/ADR-0023-common-causes.md), önerildi) | `oracle_kind`, `effective_trust`, `SE4009`, `SE4013` |
| SA-WP02 | Bileşimsel varsay–güvence | `tested in scope` ([ADR-0029](../decisions/ADR-0029-composition.md), önerildi) | Kapsam ve koşul çözücü ([ADR-0013](../decisions/ADR-0013-condition-solver.md)) |
| SA-WP03 | Yanlışlama koşucusu | `tested in scope` ([ADR-0024](../decisions/ADR-0024-falsification.md), önerildi) | Mutasyon yeterliliği ([ADR-0016](../decisions/ADR-0016-mutation-adequacy.md)) |
| SA-WP04 | İspat taşıyan hesap | `tested in scope` ([ADR-0025](../decisions/ADR-0025-rechecked-certificates.md), önerildi) | `formal/` (Lean), `enclosure` sertifika özeti |
| SA-WP05 | Doğrulama derleyicisi | `tested in scope` ([ADR-0031](../decisions/ADR-0031-test-skeletons.md), önerildi) | `plan` ve `raise_level` |
| SA-WP06 | Hedef niceliğe yönelik doğrulama | `tested in scope` ([ADR-0026](../decisions/ADR-0026-goal-oriented.md), önerildi) | `effectivity` çalışması |
| SA-WP07 | Güvence vakası motoru | `tested in scope` ([ADR-0030](../decisions/ADR-0030-assurance-case.md), önerildi) | Dışa aktarma (P5) |
| SA-WP08 | Kanıt tedarik zinciri | `tested in scope` ([ADR-0028](../decisions/ADR-0028-log-checkpoints.md), önerildi) | HMAC tasdiki (`SE4012`) |
| SA-WP09 | Sürekli geçerleme | `tested in scope` ([ADR-0027](../decisions/ADR-0027-monitoring.md), önerildi) | `current_validation` boyutu; izleme yapmaz |
| SA-WP10 | Varsayım bakımı | `tested in scope` ([ADR-0023](../decisions/ADR-0023-common-causes.md), önerildi) | Yeniden doğrulama (P7), bayat kayıt |

## SA-WP00'ın kapsamı

Karşı örnekler, düzeltme ve kanıt [ADR-0021](../decisions/ADR-0021-scoped-assurance.md) içinde. Paketin istediği ama bu adımda yapılmayanlar:

- İddia şemasının göçü: şema 1.0 korunur; sürüm kapısı `--require` ile isteğe bağlı.
- Metamorfik çalışmada tasarım alanları, etkin örnek boyutu, eşiklerin onaylı gereksinim sürümüne bağlanması: `pending`.
- Rust çekirdeğine eşdeğer birleşim: `pending`.

Paketin "yeni kanıt durumları, eşik politikası ve dış araçlar için sahibin kabulü" koşulu gereği ADR-0021 `Önerildi` durumundadır.
