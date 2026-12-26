# Tehdit modeli

SDK güvenilmeyen kaynak ağaçlarını tarar, başkalarının yazdığı üstveriyi ajanlara sunar ve "kanıt" adını taşıyan kayıtlar üretir. Bu üç işin her biri ayrı bir saldırı yüzeyidir. v0.1'de güvenlik notları sekiz belgeye dağılmıştı; burada tek modelde toplanmıştır.

## Korunan varlıklar

1. **Kanıt kayıtlarının bütünlüğü.** Bir iddianın `supported` görünmesi gerçek bir denetime dayanmalıdır.
2. **Kullanıcının makinesi ve kimlik bilgileri.** Tarama ve sorgu kod çalıştırmamalı, gizli bilgi sızdırmamalıdır.
3. **Ajanın talimat zinciri.** Katalog içeriği ajanın davranışını yönlendirememelidir.
4. **Gizli değerlendirme verisi.** Kilitli test ve altın yanıtlar uygulayıcıya ulaşmamalıdır.
5. **Özel veri.** Ham girdiler ve bunların özetleri izinsiz dışa aktarılmamalıdır.

## Güven sınırları

```mermaid
flowchart LR
    subgraph U[Güvenilmeyen]
        R[Taranan depo]
        M[Üçüncü taraf katalog ve üstveri]
        N[Ağ yanıtları]
    end
    subgraph T[Güvenilen]
        S[SDK kodu ve denetleyiciler]
        C[CI koşucusu]
    end
    subgraph H[Ayrı yetki]
        E[Değerlendirici ve gizli veri]
    end
    R -- yalnızca ayrıştırılır --> S
    M -- yalnızca bildirim --> S
    N -- izinli alan adı, sınırlı --> S
    S -- sıkıştırılmış JSON --> A[Ajan]
    C -- imzalı ham çıktı --> S
    A -. erişemez .-> E
```

## Tehditler ve önlemler

| # | Tehdit | Önlem | Kural |
|---|---|---|---|
| T1 | Tarama sırasında kod çalışması | Kaynak `ast.parse` ile okunur; içe aktarma ve `eval` yok | [SSS-PRV-004](../provenance/03_registry.md) |
| T2 | Üstverideki ifadeyle kod çalıştırma | Denetleyici izinli kimlikle seçilir; ifade çalıştırılmaz | [SSS-PRV-003](../provenance/02_contracts.md) |
| T3 | Aşırı büyük ya da iç içe girdi, dizin dışı yol | Boyut, derinlik, sayı ve yol sınırı; sembolik bağ denetimi | [SSS-SEC-004](../standards/04_release_security.md) |
| T4 | Yinelenen anahtarla ayrıştırıcı farkı | Yinelenen anahtar ve sonlu olmayan sayı reddedilir | [SSS-SEC-004](../standards/04_release_security.md) |
| T5 | Katalog metniyle istem enjeksiyonu | Serbest metin uzunluk sınırlı; ajan kuralı içeriği veri sayar | [SSS-AGT-005](../AGENTS.md) |
| T6 | Elle yazılmış sahte `pass` | Güven düzeyi; `release` yalnızca CI ve bağımsız inceleme kanıtını sayar. `ci_attested` kayıt, denetçinin `YKN_ATTESTATION_KEY` anahtarıyla doğrulanan HMAC ve kayıtla uyuşan bir koşu dosyası ister (`SE4012`, `SE4001`); `independently_reviewed` kayıt, yapılandırmadaki ve üreticiden farklı bir inceleyicinin inceleme belgesini ister (`SE4013`). Kalan risk: paylaşılan anahtar çalınırsa ya da CI işi kötü niyetliyse tasdik taklit edilebilir; inceleme belgesi imzasızdır (`tests/integration/test_evidence_forgery.py`) | [SSS-PRV-005](../provenance/04_evidence.md) |
| T7 | Kanıt dosyasının sonradan değiştirilmesi | Özet karşılaştırması; uyuşmazlıkta `SE4001` | [SSS-TST-008](../standards/03_testing_vv.md) |
| T8 | Eski kanıtın yeni koda sayılması | Konu sürümü karşılaştırması; uyuşmazlıkta `stale` | [SSS-PRV-006](../provenance/04_evidence.md) |
| T9 | Çözümleyici üzerinden iç ağa istek | İzinli alan adı; yönlendirme izlenmez; üstverideki URL indirilmez | [SSS-SEC-003](../standards/04_release_security.md) |
| T10 | Kimlik bilgisinin kayda ya da isteme sızması | Gizli bilgi taraması; ayıklama; istemde kimlik bilgisi yok | [SSS-SEC-005](../standards/04_release_security.md) |
| T11 | Gizli altın yanıtın uygulayıcıya sızması | Ayrı dosya sistemi ve yetki; değerlendirici yalnızca toplu ölçüt döndürür | [SSS-AGT-004](../AGENTS.md) |
| T12 | Tedarik zinciri: değiştirilmiş CI eylemi ya da bağımlılık | SHA'ya sabitleme, en az yetki, açık taraması | [SSS-SEC-002](../standards/04_release_security.md) |
| T13 | Rapor üzerinden betik çalıştırma | Markdown raporu HTML çalıştırmaz; metin kaçışlanır. Güvence vakasının sayfasında betik, dış adres ve yüklenen dosya yoktur; içerik politikası da bunları yasaklar | [interop](../provenance/08_interop.md) |
| T14 | Özetten hassas veri çıkarımı | Herkese açık ve özel dışa aktarma profilleri | [SSS-SEC-005](../standards/04_release_security.md) |
| T15 | Başarısız sonucun silinmesi: olay dosyası, ham dosya, testin kendisi ya da kontrol noktaları silinir veya değiştirilir | Kalan koşunun ham dosyası kaydın yerine geçer (`SE4020`); testi düzenlemek başarısızlığı kapatmaz; kontrol noktalarının listelediği kaybolursa `SE4019` ve hiçbir iddia `supported` olmaz. Kontrol noktalarının kendisi silinirse bunu yalnızca dışarıda saklanan baş gösterir (`--expect-head`, [ADR-0028](../decisions/ADR-0028-log-checkpoints.md)) | [SSS-PRV-005](../provenance/04_evidence.md) |
| T16 | Kalan testin kayıttan önce dışarıda bırakılması: `-k`, `--ignore`, atlama, bozuk `import`, yarıda kesilen koşu, hiç kaydedilmeyen yeni test | Koşu bildirimi işaretli her testin sonucunu ve bütünüyle toplanan dosyaları yazar; hükmü olmayan test ve görülmeyen dosya `SE4024`, `release` altında hata. Bildirimi silinen koşunun kayıtları notlarda sayılır. Kayıt kapalıyken kalan testin işaretini silmek günlükte görünmez ([ADR-0037](../decisions/ADR-0037-run-manifest.md)) | [SSS-PRV-005](../provenance/04_evidence.md) |
| T17 | Projenin metniyle sahte ekran çıktısı: iddiadaki, dosya adındaki ya da şüphedeki bir kaçış dizisi terminalde hükmü siler ya da değiştirir | Denetim karakterleri, yazı yönü denetimleri ve eşsiz vekiller komut çıktısında, `.md` ve `.html` raporlarında ve `.gsn.yaml` dosyasında kodlarıyla görünür; `--json` onları JSON kaçışıyla yazar. Veri dosyalarını terminale dökmek kapsam dışıdır | [SSS-SEC-004](../standards/04_release_security.md) |
| T18 | Ajan bağlantısı üzerinden projenin dışını okutmak, kod çalıştırmak ya da yazmak: projedeki bir metin ajanı buna yönlendirir | `ykn mcp` araçları yalnızca okur; proje sunucu başlarken seçilir, dosyalar onun içinde aranır, değerler seçenek sayılmayacak biçimde geçer. Yönergede alıntının talimat olmadığı yazar ([ADR-0053](../decisions/ADR-0053-connections.md)) | [SSS-AGT-005](../AGENTS.md) |

T5 için yapısal önlem şudur: `find` yanıtı serbest metin olarak yalnızca 200 karakterlik `summary` ve sınırlı `warnings` taşır; diğer alanlar kimlik ve enum değeridir ([find_response.schema.json](../schemas/find_response.schema.json)). Bu, enjeksiyon yüzeyini daraltır ama kapatmaz; ajanın içeriği talimat saymama kuralı yine gereklidir.

## Kapsam dışı

Bu model şunlara karşı koruma sağlamaz: hiç kaydedilmeyen bir koşu, CI koşucusunun kendisinin ele geçirilmesi, bağımsız inceleyicinin kasıtlı yanlış beyanı, doğru çalışan ama bilimsel olarak yanlış bir oracle, ve SDK kodundaki hatalar. Kaydedilmeyen koşuyu, CI'ın işaretli bütün testleri koşması önler. CI koşucusu ve inceleyici kurumsal süreç, oracle bağımsız oracle çeşitliliği ([SSS-TST-002](../standards/03_testing_vv.md)), SDK hatası SDK'nın kendi test takımı ile azaltılır. İmza ve özet, kaydın kimden geldiğini ve değişmediğini gösterir; içeriğinin doğru olduğunu göstermez.

## Kabul testleri

Her tehdit için en az bir olumsuz test yazılır: içe aktarmada hata fırlatan modülün taranması (T1; prototipte var), üstverideki ifadenin çalışmaması (T2), sınırı aşan girdi ve `..` içeren yol (T3), yinelenen anahtar (T4; prototipte var), elle yazılmış `pass` ile `release` politikasının geçmemesi (T6), değiştirilmiş dosya (T7), sürüm uyuşmazlığı (T8; prototipte var), izinli olmayan alan adı ve yönlendirme (T9), kaçışlanmamış HTML (T13; `tests/integration/test_case_command.py`), başarısız kaydın silinmesi (T15; `tests/unit/test_evidence_audit.py`), ekrana yazmaya çalışan iddia metni (T17; `tests/unit/test_robustness.py`), proje dışındaki dosyayı ve seçenek kılığındaki değeri isteyen araç çağrısı (T18; `tests/integration/test_mcp_server.py`).
