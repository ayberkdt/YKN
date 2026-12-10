# Katkı rehberi

Katkılar issue ve pull request ile alınır. Küçük düzeltmeler (yazım, kırık bağlantı) doğrudan PR olarak gönderilebilir; yeni kural ya da veri modeli değişikliği için önce issue açılır.

## Ortam

Python 3.11 ya da üstü gerekir.

```powershell
python -m pip install -r requirements-dev.txt
```

## PR öncesi denetim

```powershell
python -m pytest prototypes -q
```

```powershell
python tools/check_blueprint.py
```

İkisi de çıkış kodu 0 vermelidir. CI aynı iki komutu koşar.

## Kurallar

- **Yeni kural.** `standards/` ya da `provenance/` altında `### SSS-<ALAN>-NNN: başlık` biçiminde yazılır ve [kural dizinine](standards/00_rule_index.md) eklenir. Denetleyici ikisinin bire bir eşleştiğini sınar.
- **Yeni belge.** [README.md](README.md) içindeki belge tablosuna eklenir.
- **Enum ya da kimlik değişikliği.** Önce [veri modeli](architecture/03_data_model.md) değişir; şemalar ve prototipler onu izler.
- **Mimari karar.** Yeni bir ADR ile önerilir ([şablon](templates/02_records.md)); kabul edilmiş ADR düzenlenmez.
- **Doğrulanmamış bilgi.** Okunmamış kaynak, koşulmamış komut ve ölçülmemiş değer öyle işaretlenir ([VERIFICATION.md](VERIFICATION.md)). Kaynak, sonuç ve ölçüm uydurulmaz ([AGENTS.md](AGENTS.md), SSS-AGT-001).
- **Dil.** Belgeler Türkçedir; alan adları, enum değerleri, kod ve ajan istemleri İngilizcedir.

## Commit ve PR

Bir PR tek bir konuyu değiştirir. Açıklama neyin değiştiğini, koşulan komutları ve kalan riski yazar. Değişiklik [CHANGELOG.md](CHANGELOG.md) içine işlenir.

Katkılar deponun [lisansı](LICENSE) (BSD-3-Clause) altında kabul edilir.
