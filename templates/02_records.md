# Kayıt şablonları ve denetim listeleri

Kayıt örnekleri bu belgede yinelenmez; `schemas/examples/` altındaki dosyalar şemalarıyla birlikte sınanır ve yetkili örneklerdir.

| Kayıt | Şema | Örnek |
|---|---|---|
| Yöntem sözleşmesi | [method.schema.json](../schemas/method.schema.json) | [method.example.json](../schemas/examples/method.example.json) |
| Kanıt (çalıştırılmamış) | [evidence.schema.json](../schemas/evidence.schema.json) | [evidence.not_run.example.json](../schemas/examples/evidence.not_run.example.json) |
| Kaynak | [reference.schema.json](../schemas/reference.schema.json) | [reference.example.json](../schemas/examples/reference.example.json) |
| Keşif yanıtı | [find_response.schema.json](../schemas/find_response.schema.json) | [find_response.example.json](../schemas/examples/find_response.example.json) |

[evidence.pass_without_artifact.invalid.json](../schemas/examples/evidence.pass_without_artifact.invalid.json) bilerek geçersizdir: dosyası, konu sürümü ve üreteni olmayan bir `pass` kaydının şema tarafından reddedildiğini gösterir.

Kayıt yazarken: bilinmeyen alan `null` bırakılır, boş dizgeyle doldurulmaz. Konum okunmadan yazılmaz. Kesin doğrusal dönüşüm ile doğrusal olmayan birinci mertebe yaklaşıklık ayrı yöntem ya da ayrı iddia olarak kaydedilir. Şemanın denetleyemediği tutarlılıklar (biçim eksenlerinin uyumu, `reference_id`nin kaynak deposunda bulunması, `claim_id` önekinin `method_id` ile aynı olması) dizin kurucuda ayrıca denetlenir.

## ADR şablonu

```markdown
# ADR-NNNN: Başlık

Durum: Önerildi | Kabul edildi | Yerine geçildi (ADR-MMMM) · Tarih: YYYY-AA-GG · Karar sahibi:

## Bağlam
## Bulgular            (doğrulanan olgular, kaynağıyla)
## Seçenekler          ("hiçbir şey yapmama" dahil)
## Karar
## Sonuçlar            (API, bağımlılık, çalışma zamanı, bilimsel risk)
## Reddedilen seçenekler
## Kabul testi
```

## Yöntem RFC şablonu

```markdown
# RFC: <method_id>

## Problem ve kullanım amacı
## Kaynak ve kesin konum          (okunmadıysa: pending)
## Türetim
## Varsayımlar; girdi ve çıktının birimi ve çerçevesi
## Sayısal kararlılık ve koşullanma
## Algoritma ve seçilmeyen alternatifler
## Karmaşıklık
## API ve hata davranışı
## Bağımsız oracle ve toleransın gerekçesi
## Doğrulama ile fiziksel geçerlemenin ayrımı
## İddialar ve kanıt gereksinimleri  (required_claims)
## Desteklenmeyen durumlar
## Kabul testleri ve kıyaslama protokolü
## İnceleme onayı
```

Özgünlük iddiası varsa ilgili çalışma karşılaştırması ayrı bir bölüm olarak eklenir.

## Test–iddia bildirimi

Kanıt kaydının kapsamı test çıktısından değil bu bildirimden gelir ([SSS-TST-008](../standards/03_testing_vv.md)). Biçim önerisi; P3.4'te kesinleşir.

```json
{
  "schema_version": "1.0",
  "bindings": [
    {
      "test": "tests/reference/test_linear_covariance.py::test_linear_covariance_closed_form",
      "claim_id": "example.uq.linear_covariance#float64_implementation",
      "kind": "independent_numerical_test",
      "scope": {"backend": {"set": ["numpy"]}, "dtype": {"set": ["float64"]}, "dimension": {"points": [2]}},
      "oracle": {"kind": "hand_derivation", "revision": null, "shared_dependencies": []},
      "tolerance": {"rtol": "1e-12", "atol": "1e-12", "rationale": "exact small integers in float64"}
    }
  ]
}
```

## PR denetim listesi

- [ ] Kapsam bir kayda ya da ADR'ye bağlı; ilgisiz yeniden düzenleme yok
- [ ] Var olan yöntem arandı; yinelenen uygulama yok
- [ ] Public API, imza, biçim, birim ve hatalar belgeli
- [ ] Yöntem ve atıf üstverisi incelendi; bilinmeyenler açık
- [ ] Bağımsız oracle ve olumsuz testler var; tolerans gevşetilmedi
- [ ] Gerçek lint, tip ve test çıktısı ile atlanan denetimler eklendi
- [ ] Paketleme değiştiyse temiz kurulum yapıldı
- [ ] Kanıt etkisi ile sürüm ve kaldırma sonuçları kaydedildi
- [ ] Gizli bilgi, gizli değerlendirme verisi ya da lisanssız dosya yok
- [ ] Kalan riskler, bilinmeyenler ve sonraki işler listelendi

## Teslim kaydı

```markdown
Görev: <kimlik>            Taban → uç commit: <sha> → <sha>
Durum: implemented | verified in scope | not validated | pending

Değişen dosyalar:
Public API değişikliği:    yok | <açıklama>
Yöntem kimlikleri:
Kaynak inceleme durumu:

Komutlar ve çıkış kodları:
  <komut>   → <kod>   (<geçen>/<kalan>/<atlanan>)
Çalıştırılamayan denetimler ve nedeni:

Bağımsız oracle:           İspat durumu:
Kanıt kimlikleri:
Kıyaslama kapsamı ve sonucu:
Bilinen engeller ve kalan riskler:
```

Rapor olgu ve dosya yolu içerir; övgü ya da dayanaksız güvence içermez ([SSS-AGT-003](../AGENTS.md)).
