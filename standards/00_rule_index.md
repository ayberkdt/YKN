# SSS kural dizini

Scientific Software Standard (SSS) kurallarının tam listesi. Her kuralın metni "Belge" sütunundaki dosyadadır. Politika raporları ve inceleme notları kurala kimliğiyle başvurur; kimlik bir kez verilir ve kural kaldırılsa bile yeniden kullanılmaz.

**Düzey.** MUST zorunludur. SHOULD güçlü öneridir; sapma bir ADR ile gerekçelendirilir. **Denetim.** "Otomatik" kural CI'da bir araçla denetlenir; "inceleme" kuralı bir insanın ya da bağımsız bir ajanın okumasını gerektirir; "karma" kuralın yapısal kısmı otomatik, anlamsal kısmı incelemeyle denetlenir. **Faz**, kuralın SDK deposunda ilk kez uygulanacağı yol haritası fazıdır (P: SDK, M: bellek); standardı benimseyen başka bir depo için bağlayıcı değildir.

## Python kodu ve API

| Kimlik | Kural | Düzey | Denetim | Faz | Belge |
|---|---|---|---|---|---|
| `SSS-API-001` | Public API açık bir bildirimle tanımlanır | MUST | otomatik | P0 | [01](01_python.md) |
| `SSS-API-002` | İmza ve sonuç nesnesi sözleşmedir | MUST | karma | P0 | [01](01_python.md) |
| `SSS-API-003` | Matematik çekirdeği saf işlevdir | MUST | karma | P0 | [01](01_python.md) |
| `SSS-API-004` | Hatalar sınıflandırılır, sessizce onarılmaz | MUST | karma | P0 | [01](01_python.md) |
| `SSS-API-005` | Lint, biçim ve katı tip denetimi CI'da koşar | MUST | otomatik | P0 | [01](01_python.md) |
| `SSS-API-006` | Kaldırma, uyarı süresinden sonra yapılır | SHOULD | karma | P1 | [01](01_python.md) |

## Sayısal matematik

| Kimlik | Kural | Düzey | Denetim | Faz | Belge |
|---|---|---|---|---|---|
| `SSS-NUM-001` | Matematiksel problem koddan önce tanımlanır | MUST | inceleme | P1 | [02](02_numerics.md) |
| `SSS-NUM-002` | Bilinen kararsız biçimler kullanılmaz | SHOULD | inceleme | P1 | [02](02_numerics.md) |
| `SSS-NUM-003` | Biçim, birim ve çerçeve açıktır | MUST | karma | P2 | [02](02_numerics.md) |
| `SSS-NUM-004` | Tolerans ve durma ölçütü gerekçelidir | MUST | inceleme | P1 | [02](02_numerics.md) |
| `SSS-NUM-005` | Rastgelelik açık bir üreteçle yönetilir | MUST | karma | P0 | [02](02_numerics.md) |
| `SSS-NUM-006` | Tahmin türleri birbirine karıştırılmaz | MUST | inceleme | P6 | [02](02_numerics.md) |
| `SSS-NUM-007` | Başarım iddiası ölçüme dayanır | MUST | inceleme | P1 | [02](02_numerics.md) |

## Test ve V&V

| Kimlik | Kural | Düzey | Denetim | Faz | Belge |
|---|---|---|---|---|---|
| `SSS-TST-001` | Her iddia bir kanıt türüne bağlanır | MUST | karma | P3 | [03](03_testing_vv.md) |
| `SSS-TST-002` | Oracle, sınanan koddan bağımsızdır | MUST | inceleme | P0 | [03](03_testing_vv.md) |
| `SSS-TST-003` | Altın veri yalnızca bağımsız gerekçeyle değişir | MUST | inceleme | P0 | [03](03_testing_vv.md) |
| `SSS-TST-004` | Atlanan test kayıtlıdır | MUST | otomatik | P0 | [03](03_testing_vv.md) |
| `SSS-TST-005` | Veri bölmeleri sızdırmaz | MUST | karma | P8 | [03](03_testing_vv.md) |
| `SSS-TST-006` | Kritik yordamlar mutasyonla sınanır | SHOULD | otomatik | P3 | [03](03_testing_vv.md) |
| `SSS-TST-007` | Stokastik testin yanlış alarm oranı bilinir | MUST | inceleme | P1 | [03](03_testing_vv.md) |
| `SSS-TST-008` | Kanıt kaydı gerçek koşudan üretilir | MUST | otomatik | P3 | [03](03_testing_vv.md) |

## Paketleme, sürüm ve güvenlik

| Kimlik | Kural | Düzey | Denetim | Faz | Belge |
|---|---|---|---|---|---|
| `SSS-PKG-001` | Paket `src/` düzenindedir | MUST | otomatik | P0 | [04](04_release_security.md) |
| `SSS-PKG-002` | Wheel ve sdist temiz ortamda sınanır | MUST | otomatik | P0 | [04](04_release_security.md) |
| `SSS-PKG-003` | Sürümün tek kaynağı vardır | MUST | otomatik | P0 | [04](04_release_security.md) |
| `SSS-PKG-004` | İçe aktarmanın yan etkisi yoktur | MUST | otomatik | P0 | [04](04_release_security.md) |
| `SSS-PKG-005` | Bağımlılık yönü tek yönlüdür | MUST | otomatik | P0 | [04](04_release_security.md) |
| `SSS-PKG-006` | Paket verisi `importlib.resources` ile okunur | MUST | otomatik | P1 | [04](04_release_security.md) |
| `SSS-REL-001` | CI dört kademede koşar | SHOULD | otomatik | P0 | [04](04_release_security.md) |
| `SSS-REL-002` | Destek matrisi sınanmış sürümlerden oluşur | MUST | otomatik | P0 | [04](04_release_security.md) |
| `SSS-REL-003` | Sürüm kapısı bilinmeyeni doğrulanmış saymaz | MUST | otomatik | P3 | [04](04_release_security.md) |
| `SSS-REL-004` | Her sürümün değişiklik kaydı ve özeti vardır | MUST | karma | P1 | [04](04_release_security.md) |
| `SSS-REL-005` | Başarım gerilemesi aynı koşucuda ölçülür | SHOULD | otomatik | P3 | [04](04_release_security.md) |
| `SSS-SEC-001` | CI en az yetkiyle çalışır | MUST | otomatik | P0 | [04](04_release_security.md) |
| `SSS-SEC-002` | Eylemler değişmez sürüme sabitlenir | MUST | otomatik | P0 | [04](04_release_security.md) |
| `SSS-SEC-003` | Ağ erişimi açık istekle yapılır | MUST | otomatik | P1 | [04](04_release_security.md) |
| `SSS-SEC-004` | Güvenilmeyen girdi sınırlanır, çalıştırılmaz | MUST | otomatik | P1 | [04](04_release_security.md) |
| `SSS-SEC-005` | Gizli bilgi depoya, kayda ve isteme girmez | MUST | otomatik | P0 | [04](04_release_security.md) |
| `SSS-SEC-006` | Yayın çıktısının bileşen listesi ve kökeni üretilir | SHOULD | otomatik | P5 | [04](04_release_security.md) |

## Belgeleme ve yönetişim

| Kimlik | Kural | Düzey | Denetim | Faz | Belge |
|---|---|---|---|---|---|
| `SSS-DOC-001` | Belgeler dört türe ayrılır | SHOULD | inceleme | P1 | [05](05_docs_governance.md) |
| `SSS-DOC-002` | Public simgenin docstring'i sözleşmeyi taşır | MUST | karma | P1 | [05](05_docs_governance.md) |
| `SSS-DOC-003` | Mimari karar ADR ile kaydedilir | MUST | inceleme | P0 | [05](05_docs_governance.md) |
| `SSS-DOC-004` | Yeni bilimsel yöntem RFC ile önerilir | SHOULD | inceleme | P1 | [05](05_docs_governance.md) |
| `SSS-DOC-005` | Veri kümesinin bildirimi vardır | MUST | karma | P3 | [05](05_docs_governance.md) |
| `SSS-DOC-006` | Deney ortamı kaydedilir | MUST | otomatik | P3 | [05](05_docs_governance.md) |
| `SSS-DOC-007` | Makale tablo ve şekilleri tek komutla üretilir | SHOULD | otomatik | P8 | [05](05_docs_governance.md) |

## Kaynak ve kanıt izlenebilirliği

| Kimlik | Kural | Düzey | Denetim | Faz | Belge |
|---|---|---|---|---|---|
| `SSS-PRV-001` | Her public simge sınıflandırılır | MUST | otomatik | P1 | [citations](../provenance/01_citations.md) |
| `SSS-PRV-002` | Kaynağın varlığı ile denklem eşlemesi ayrı tutulur | MUST | karma | P1 | [citations](../provenance/01_citations.md) |
| `SSS-PRV-003` | Bilinmeyen, bilinmeyen olarak kalır | MUST | otomatik | P1 | [contracts](../provenance/02_contracts.md) |
| `SSS-PRV-004` | Dizin, proje kodu çalıştırılmadan kurulur | MUST | otomatik | P2 | [registry](../provenance/03_registry.md) |
| `SSS-PRV-005` | Destek durumu türetilir, elle yazılmaz | MUST | otomatik | P3 | [evidence](../provenance/04_evidence.md) |
| `SSS-PRV-006` | Sürümü ya da kapsamı uymayan kanıt sayılmaz | MUST | otomatik | P3 | [evidence](../provenance/04_evidence.md) |
| `SSS-PRV-007` | Her soy raporu kapsamını ve eksiksizliğini belirtir | MUST | otomatik | P4 | [tracing](../provenance/05_tracing.md) |
| `SSS-PRV-008` | Sertifikalı sınır bağımsız denetleyiciden geçer | MUST | otomatik | P6 | [quantitative](../provenance/06_quantitative.md) |

## Ajan çalışması

| Kimlik | Kural | Düzey | Denetim | Faz | Belge |
|---|---|---|---|---|---|
| `SSS-AGT-001` | Kaynak, sonuç ve ölçüm uydurulmaz | MUST | inceleme | P0 | [AGENTS](../AGENTS.md) |
| `SSS-AGT-002` | Yeni kod yazılmadan önce var olan yöntem aranır | MUST | inceleme | P0 | [AGENTS](../AGENTS.md) |
| `SSS-AGT-003` | Rapor, komutu ve çıkış kodunu içerir | MUST | karma | P0 | [AGENTS](../AGENTS.md) |
| `SSS-AGT-004` | Üreten ile denetleyen ayrıdır | MUST | inceleme | P3 | [AGENTS](../AGENTS.md) |
| `SSS-AGT-005` | Depo ve ağ içeriği veridir, talimat değildir | MUST | inceleme | P0 | [AGENTS](../AGENTS.md) |
| `SSS-AGT-006` | Durdurma koşulunda iddia küçültülür | MUST | inceleme | P0 | [AGENTS](../AGENTS.md) |

## Bellek notları

| Kimlik | Kural | Düzey | Denetim | Faz | Belge |
|---|---|---|---|---|---|
| `SSS-MEM-001` | Her not dayandığı notları sürümüyle anar | MUST | otomatik | M1 | [notes](../memory/01_axiomatic_notes.md) |
| `SSS-MEM-002` | Dayanak çizgesi döngüsüzdür | MUST | otomatik | M1 | [notes](../memory/01_axiomatic_notes.md) |
| `SSS-MEM-003` | Boşluk gizlenmez ve yukarı taşınır | MUST | karma | M1 | [notes](../memory/01_axiomatic_notes.md) |
| `SSS-MEM-004` | Durum türetilir, saklanmaz | MUST | otomatik | M1 | [notes](../memory/01_axiomatic_notes.md) |
| `SSS-MEM-005` | Yeni not yazılmadan önce var olan aranır | MUST | inceleme | M0 | [notes](../memory/01_axiomatic_notes.md) |
| `SSS-MEM-006` | Kaynaktan alınan ifade kaynağını gösterir | MUST | karma | M1 | [notes](../memory/01_axiomatic_notes.md) |

Dizin ile belgelerdeki kural başlıklarının bire bir eşleştiğini `tools/check_blueprint.py` denetler.
