# Kaynak arşivi

Kararların ve literatür notunun dayandığı belgelerin yerel kopyaları. [manifest.json](manifest.json) her kaynak için başlığı, yazarları, adresi, kimliği (DOI, arXiv, SAND), hangi kararda kullanıldığını, hangi bölümlerinin okunduğunu, boyutunu ve SHA-256 özetini tutar.

Dosyalar `sources/pdf/` ve `sources/text/` altında durur ve depoya girmez: yeniden dağıtım hakları denetlenmedi. Arşivi denetlemek ya da başka bir makinede yeniden kurmak için:

```
python tools/sources.py verify
python tools/sources.py fetch
python tools/sources.py pin
```

`fetch` yalnızca adresi ve özeti kayıtlı olan eksik dosyaları indirir. İndirilen dosyanın özeti arşivdekiyle uyuşmazsa onu saklamaz ve `CHANGED` yazar: yayımcı belgeyi değiştirmiş demektir. İki Romero sunumunun adresi kaydedilmedi; bunlar yalnızca yerel kopyada bulunur.

Özeti olmayan kayıt (`"sha256": null`) çevrimiçi okunmuş ama saklanmamış bir kaynaktır. Okunan baytları sabitleyen bir şey yoktur; `verify` onu `ONLINE` diye ayrı listeler ve eşleşen kaynaklara katmaz. `pin`, bu kaynakları indirir ve bugünkü özetlerini listeye yazar. Sabitlenen dosyadaki bölümler `read` alanındakilerle karşılaştırılmadan kaynağa dayanılmaz. Kayıtlı bir özet hiçbir komutla değişmez.

"Okunan bölümler" alanı okuma derecesini belirtir. Bir kaynağın listede bulunması, tamamının okunduğu anlamına gelmez. Ayrıntı: [literatür notu](../research/04_literature_2026-12.md).
