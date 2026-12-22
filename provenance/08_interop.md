# Birlikte çalışabilirlik ve raporlama

Yeni bir çizge biçimi ya da ontoloji icat edilmez; var olan standartlara eşleme yapılır ve standardın karşılamadığı kısım adlandırılmış uzantı olarak eklenir.

## Standartlara eşleme

| Standart | Karşıladığı | Bu projede |
|---|---|---|
| W3C PROV | Entity, Activity, Agent; `used`, `wasGeneratedBy`, `wasDerivedFrom` | Değer ve dosya Entity, işlem ve inceleme Activity, yazılım ve kişi Agent; iddia ve kapsam uzantıdır |
| Workflow Run RO-Crate | İş akışı girdi, çıktı ve yürütme üstverisinin JSON-LD paketi | Açık çizge uygun ayrıntı düzeyinde dışa aktarılır |
| FAIRSCAPE / EVI | Kanıt çizgeleri | Dışa aktarma bağdaştırıcısı; iddia desteği karşılaştırılır |
| CFF, CodeMeta | Yazılım kimliği ve atıf üstverisi | Yazılımın kendisi için; denklem düzeyindeki bağlantının yerini tutmaz |
| BibTeX, CSL-JSON | Literatür kaydı | Kaynakça dışa aktarımı |
| DueCredit | Çalışma zamanı atıf toplama | İçe ve dışa aktarma; sözleşme uydurulmaz |
| SBOM (SPDX, CycloneDX) | Bağımlılık envanteri | Yayın çıktısı için; bilimsel kaynak kanıtı değildir |

Bir profilin zorunlu alanları üretilemiyorsa o profile uygunluk iddia edilmez; çıktı "kısmi eşleme" olarak etiketlenir.

## Dışa aktarma paketi

```text
run-evidence/
  manifest.json            # şema sürümü, sağlama toplamları, gizlilik düzeyi, koşu kimliği
  references.bib           # seçilen atıflar ve hangi kümeyi gösterdiği
  citations.json           # konumlar ve kaynak ilişkileri
  methods.json             # yöntem sürümleri ve koşulları
  provenance.json          # tipli çizge ve eksiksizlik
  evidence.json            # uygulanabilir ve bayat kanıt
  error_budget.json        # tahmin türüne göre ayrılmış
  revalidation.json        # varsa gereken eylemler
  environment.json         # tekrar üretim bilgisi
  audit.md                 # insan için rapor
  paper.md                 # makale için yöntem ve V&V tabloları (--format paper)
  ro-crate-metadata.json   # isteğe bağlı
```

Varsayılan paket yalnızca üstveri içerir; ham girdi ve dosyalar açık istek ve izinle eklenir. Hassas verinin özeti bilgi sızdırabildiğinden paket herkese açık ve özel olmak üzere iki profilde üretilir. Dosya yolları görelidir ve dizin dışına çıkamaz. Markdown raporu HTML ya da betik çalıştırmaz; güvenilmeyen metin kaçışlanır.

Kaynakçada yayın, yazılım ve veri ayrı atıflanır. Soy kümesi kendiliğinden kaynakça değildir; kaynakçaya girecek kayıtları kullanıcı seçer. Aynı DOI tekilleştirilir, birden çok konum korunur; BibTeX alanı uydurulmaz. Rapor çözülmemiş kaynak çatışmalarını, desteklenmeyen yöntemleri ve iz boşluklarını listeler.

`paper.md` aynı anlık görüntüden dört tablo üretir: her sonucun dayandığı yöntem, kaynak (konumuyla), varsayım ve commit; kimliğe göre birleştirilmiş model varsayımları; iddia × kanıt türü doğrulama matrisi; gönderim öncesi açık maddeler (desteklenmeyen iddia ve onu kapatacak en küçük kanıt kümeleri, konumsuz atıf, depoda olmayan kaynak, eksik soy). Her tablonun üstündeki başlık tablonun gösterdiğini sayıyla söyler; sorunlu satırlar önce gelir; değer yoksa `—` yazılır. Metin yazar için taslaktır, hiçbir koşulu değerlendirmez.

## Rapor bölümleri

Rapor başlığı sonuç kimliğini, üretim tarihini, commit ve çıktı özetini, koşu kipini, kullanım amacını, kapsamı ve toleransı taşır. Bölümler sırasıyla:

1. Sonuçlar ve birimleri
2. Kaynaklar ve denklemler; ilişki ve inceleme durumu
3. Koşullar: `pass`, `fail`, `unknown`
4. Kanıtlar: tarih, sürüm, kapsam, durum
5. Hata bütçesi: tahmin türü ve birim
6. Eksiksizlik, dışlananlar, çözülmemiş riskler
7. Yeniden üretim komutları ve ortam
8. Varsa etkilenen çıktılar ve yeniden doğrulama

Tek bir güven puanı verilmez. Rapordaki `supported` kapsam ve politikaya bağlıdır. Sayısal hata bütçesi yoksa ilgili bölüme `not established` yazılır.

## P5 kabul testleri

CFF dosyası var olan doğrulayıcıyla, PROV ve RO-Crate çıktısı profil doğrulayıcısıyla denetlenir; BibTeX sağlam bir ayrıştırıcıyla gidiş-dönüş sınanır ve düzenli ifadeyle ayrıştırılmaz. Gidiş-dönüş testi yalnızca şema geçerliliğine değil sayılara, kimliklere ve anlama bakar: kaynak bağlantıları korunur, çıktı seçimi korunur, kanıt iptali kaybolmaz. Desteklenmeyen dışa aktarma açık tanı üretir. JSON belirlenimciliği, gizlilik profili ve sağlama toplamları sınanır. Birlikte çalışabilirlik testleri olanak varsa projenin kendi ayrıştırıcısından bağımsız bir araçla yapılır. Çevrimiçi DOI çözümlemesi açık istek gerektirir.

**Pakette (P5).** `ykn export --format json|bibtex|markdown|prov|ro-crate --output DIZIN [--profile public|private] [--run RUN] [--reference ID | --all-references] [--generated-at ZAMAN]` yukarıdaki düzeni salt okunur bir anlık görüntüden yazar ([src/ykn/reporting/](../src/ykn/reporting/)); hiçbir dosya ve proje kodu çalıştırılmaz, katalog bellekte kurulur, kanıt dizini diske yazılmaz. Bu belge PROV için bir serileştirme adlandırmadığından eşleme PROV-O (W3C önerisi, 2013) JSON-LD olarak ayrı `prov.jsonld` dosyasına yazılır; `provenance.json` paketin kendi tipli çizgesi (koşular ve çıktı soyu) olarak kalır. RO-Crate üstverisi RO-Crate 1.1 bağlamı ve Process Run Crate profiliyle yazılır. PROV, RO-Crate ve BibTeX profil doğrulayıcıları bu ortamda kurulu olmadığından üçü de `manifest.json` içinde `partial` etiketlenir ve geçtikleri yapısal denetimler listelenir ([src/ykn/adapters/prov.py](../src/ykn/adapters/prov.py), [src/ykn/adapters/rocrate.py](../src/ykn/adapters/rocrate.py)); `validated` yalnızca dış doğrulayıcı geçtikten sonra yazılabilir. `revalidation.json` P7'den önce etki analizi olmadığından yazılmaz ve manifest bunu kaydeder. `public` profil değer ve parametre özetlerini siler, `private` profil özetleri tutar; ham değer hiçbir profilde dışa aktarılmaz. `CITATION.cff` paketin parçası değildir; deponun kendi dosyası testte yalnızca zorunlu anahtarlar için yapısal olarak denetlenir (`cffconvert --validate` onu 23 Aralık 2026'da geçerli buldu, V-144). Manifest biçimi `schemas/export_manifest.schema.json`.

Kaynaklar: [W3C PROV](https://www.w3.org/TR/prov-overview/), [Workflow Run RO-Crate](https://www.researchobject.org/workflow-run-crate/), [FAIRSCAPE](https://fairscape.github.io/), [CFF](https://citation-file-format.github.io/), [CodeMeta](https://codemeta.github.io/), [DueCredit](https://github.com/duecredit/duecredit).
