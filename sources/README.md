# Kaynak arşivi

Kararların ve literatür notunun dayandığı belgelerin yerel kopyaları. [manifest.json](manifest.json) her kaynak için başlığı, yazarları, adresi, kimliği (DOI, arXiv, SAND), hangi kararda kullanıldığını, hangi bölümlerinin okunduğunu, boyutunu ve SHA-256 özetini tutar.

PDF'ler `sources/pdf/` altında durur ve depoya girmez: yeniden dağıtım hakları denetlenmedi. Arşivi denetlemek ya da başka bir makinede yeniden kurmak için:

```
python tools/sources.py verify
python tools/sources.py fetch
```

`fetch` yalnızca adresi kayıtlı ve eksik olan dosyaları indirir. İndirilen dosyanın özeti arşivdekiyle uyuşmazsa onu saklamaz ve `CHANGED` yazar: yayımcı belgeyi değiştirmiş demektir. İki Romero sunumunun adresi kaydedilmedi; bunlar yalnızca yerel kopyada bulunur.

"Okunan bölümler" alanı okuma derecesini belirtir. Bir kaynağın listede bulunması, tamamının okunduğu anlamına gelmez. Ayrıntı: [literatür notu](../research/04_literature_2026-12.md).
