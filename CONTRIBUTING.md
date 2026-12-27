# Katkı rehberi

Katkılar issue ve pull request ile alınır. Küçük düzeltmeler (yazım, kırık bağlantı) doğrudan PR olarak gönderilebilir; yeni kural ya da veri modeli değişikliği için önce issue açılır.

## Ortam

Python 3.11 ya da üstü gerekir.

```powershell
python -m pip install -e . -r requirements-dev.txt
```

## PR öncesi denetim

```powershell
python -m pytest -q
```

```powershell
python tools/check_blueprint.py
```

```powershell
python -m ykn test --strict
```

Üçü de çıkış kodu 0 vermelidir. CI aynı komutları koşar. Sonuncusu YKN'nin kendi iddialarını sınar ([`claims/`](claims)): bir işlevin formülü değiştiyse iddiası yeniden gösterilir. Biri karşı çıkıyorsa tolerans büyütülmez; kodun, beklenen değerin ya da iddianın hangisinin yanlış olduğu bulunur.

## Kurallar

- **Yeni kural.** `standards/` ya da `provenance/` altında `### SSS-<ALAN>-NNN: başlık` biçiminde yazılır ve [kural dizinine](standards/00_rule_index.md) eklenir. Denetleyici ikisinin bire bir eşleştiğini sınar.
- **Yeni belge.** [README.md](README.md) içindeki belge tablosuna eklenir.
- **Enum ya da kimlik değişikliği.** Önce [veri modeli](architecture/03_data_model.md) değişir; şemalar ve paket onu izler.
- **Mimari karar.** Yeni bir ADR ile önerilir ([şablon](templates/02_records.md)); kabul edilmiş ADR düzenlenmez.
- **Doğrulanmamış bilgi.** Okunmamış kaynak, koşulmamış komut ve ölçülmemiş değer öyle işaretlenir ([VERIFICATION.md](VERIFICATION.md)). Kaynak, sonuç ve ölçüm uydurulmaz ([AGENTS.md](AGENTS.md), SSS-AGT-001).
- **Dil.** Belgeler Türkçedir; alan adları, enum değerleri, kod, ajan istemleri, README ve STATUS İngilizcedir. Dört kılavuzun İngilizcesi [`docs/`](docs/first_steps.md) dizinindedir. Komutu ya da çıktısı değişen kılavuz iki dilde birlikte değişir; bir test ikisini karşılaştırır ve komutları ikisinden de koşar.

## Commit ve PR

Bir PR tek bir konuyu değiştirir. Açıklama neyin değiştiğini, koşulan komutları ve kalan riski yazar. Değişiklik [CHANGELOG.md](CHANGELOG.md) içine işlenir.

Katkılar deponun [lisansı](LICENSE) (BSD-3-Clause) altında kabul edilir.
