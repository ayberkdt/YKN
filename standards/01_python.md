# SSS: Python kodu ve API

Bu kurallar herhangi bir bilimsel Python kütüphanesine uygulanabilir ve SDK'yı gerektirmez. Kod örnekleri tasarım örneğidir; çalıştırılmış olanlar `prototypes/` altındadır ve [VERIFICATION.md](../VERIFICATION.md) içinde listelenir.

### SSS-API-001: Public API açık bir bildirimle tanımlanır

Public API, belgelenmiş içe aktarma yolları ile bunların davranış sözleşmesidir. Bir adın `_` ile başlamaması onu public yapmaz; public simgeler paketlerin `__all__` listesinde ve API anlık görüntüsünde (`api_snapshot.json`) yer alır.

- MUST: Her public alt paket `__all__` tanımlar; `from x import *` kullanılmaz.
- MUST: API anlık görüntüsü içe aktarma yolunu, imzayı ve sonuç alanlarını içerir; CI anlık görüntü ile kod arasındaki farkı hata sayar. Anlık görüntünün güncellenmesi inceleme gerektirir.
- MUST: Yeni dunder adı icat edilmez. `_helper`, `_module.py` ve `self._state` iç kullanımdır; `__x` yalnızca ad karıştırmadır, erişim denetimi değildir.

```python
# numerics/__init__.py
from ._factorization import cholesky
from ._solve import solve

__all__ = ["cholesky", "solve"]
```

`_` öneki bilimsel sorumluluğu kaldırmaz: iç yardımcı bir işlevin davranışı değişince ona dayanan public yöntemlerin kanıtı eskir ([SSS-PRV-006](../provenance/04_evidence.md)).

### SSS-API-002: İmza ve sonuç nesnesi sözleşmedir

```python
from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray


@dataclass(frozen=True, slots=True)
class SolverResult:
    x: NDArray[np.float64]
    residual_norm: float
    iterations: int
    status: Literal["converged", "max_iter", "invalid_model"]
    message: str


def solve_system(
    A: NDArray[np.float64], b: NDArray[np.float64], *, rtol: float = 1e-10, max_iter: int = 100
) -> SolverResult: ...
```

- MUST: Public işlev tip açıklamalıdır; ayar parametreleri yalnızca anahtar sözcükle verilir.
- MUST: Yakınsamayan çözücü başarılı sonuç gibi dönmez; durum ya sonuç nesnesinin `status` alanında ya da belgelenmiş bir istisnadadır.
- MUST: İşlev girdi dizisini değiştirmiyorsa bu test edilir; değiştiriyorsa imzada ve docstring'de yazar.
- SHOULD: `Any` yalnızca dış sınırda kullanılır; her `type: ignore` satırı hata koduyla ve gerekçesiyle yazılır.

Tip açıklaması biçim, pozitif yarı tanımlılık, birim ya da tanım kümesi güvencesi vermez; bunlar çalışma zamanı denetimi ister. `frozen=True` içindeki `ndarray`i değişmez yapmaz: sonucun değişmezliği sözleşmenin parçasıysa dizi kopyalanır ya da salt okunur yapılır ve maliyeti belgelenir. `Protocol` davranış arayüzü için kullanılır; tek uygulaması olan soyut taban sınıf yazılmaz.

### SSS-API-003: Matematik çekirdeği saf işlevdir

- MUST: Çekirdek işlev dosya okumaz, günlük yazmaz, genel durumu değiştirmez, çizim üretmez, ağa çıkmaz.
- MUST: Girdi doğrulaması public sınırda bir kez yapılır. Doğrulanmış girdi bekleyen iç çekirdek bunu adında ya da sözleşmesinde belirtir (`_unchecked`).
- MUST: Birim dönüşümü sınırda ve açıkça yapılır; çekirdek tek bir birim sisteminde çalışır.
- SHOULD: Modül amaç adı taşır (`_covariance_checks.py`, `_rng.py`, `_convergence.py`). Her şeyi toplayan `utils.py` açılmaz.

Dosya uzunluğu bölme ölçütü değildir; uyum, bağlaşım, değişim sıklığı ve sorumluluk ölçüttür. Bir işlev yalnızca satır sayısını azaltmak için bölünmez. Saflık, yürütme izinin doğruluğunun da ön koşuludur: genel duruma dokunan bir işlev, kaydedilmemiş bir veri bağımlılığı yaratır ([provenance/05_tracing.md](../provenance/05_tracing.md)).

### SSS-API-004: Hatalar sınıflandırılır, sessizce onarılmaz

| Durum | Davranış |
|---|---|
| Geçersiz kullanıcı argümanı | `ValueError` ya da `TypeError` |
| Biçim uyuşmazlığı | Beklenen ve gelen biçimi yazan hata |
| Yakınsamama | `status` alanı ya da belgelenmiş istisna |
| Geçerlilik bölgesi dışına çıkma | Uyarı ve sonuçta işaret |
| Desteklenmeyen fiziksel rejim | Hata ya da `unknown` |

- MUST: `nan_to_num`, sessiz kırpma ve kovaryans özdeğer onarımı yalnızca çağıranın açık isteğiyle yapılır; düzeltmenin büyüklüğü sonuçta raporlanır.
- MUST: Girdi doğrulaması `assert` ile yapılmaz; `python -O` `assert`i kaldırır.
- MUST: Kör `except Exception` yazılmaz. Yeniden fırlatılan istisna `raise ... from exc` ile kök nedeni korur.
- MUST: Kütüphane içe aktarılırken `logging.basicConfig` çağrılmaz; günlükleme çağıranın tercihidir.
- SHOULD: `NaN` yayılım politikası her public işlev için belgelenir.

### SSS-API-005: Lint, biçim ve katı tip denetimi CI'da koşar

- MUST: Ruff (lint ve biçim), katı kipte mypy ya da Pyright ve pytest her PR'da koşar.
- MUST: Lint muafiyeti satır düzeyinde ve gerekçelidir.
- SHOULD: Eski kodu olan depoda mevcut ihlaller bir taban çizgisine alınır ve yalnızca yeni ihlaller engellenir.

Public simge sayısı, kapsama yüzdesi ya da test sayısı kalite hedefi değildir; tek başına raporlanmaz.

### SSS-API-006: Kaldırma, uyarı süresinden sonra yapılır

- SHOULD: Yeniden adlandırılan ya da kaldırılacak public simge en az bir küçük sürüm boyunca `DeprecationWarning` (`stacklevel=2`) verir; uyarı kaldırma sürümünü ve yeni yolu yazar.
- SHOULD: Kaldırma, değişiklik kaydında ve geçiş belgesinde yer alır; eski yolun uyarı verdiğini bir test doğrular.

Public işleve isteğe bağlı, yalnızca anahtar sözcükle verilen parametre eklemek uyumluluğu bozmaz. Varsayılan davranışı değiştirmek bozar ve sayısal sonucu etkiliyorsa ilgili kanıtı da eskitir.

## İnceleme soruları

1. İmza, `dtype`, biçim, birim, yayınlama (broadcast), girdi değişimi ve hata davranışı belgeli mi?
2. Aynı `operation` için depoda başka bir yöntem var mı ([SSS-AGT-002](../AGENTS.md))?
3. Yeni içe aktarma bağımlılık yönünü bozuyor mu; içe aktarmanın yan etkisi var mı?
4. Public sınır değişti mi; değiştiyse API anlık görüntüsü ve değişiklik kaydı güncel mi?
5. Girdi doğrulaması çekirdekten ayrı mı?
6. Sözleşmedeki her madde bir testle sınanabiliyor mu?

Kaynaklar: [PEP 8](https://peps.python.org/pep-0008/), [PEP 484](https://peps.python.org/pep-0484/), [PEP 561](https://peps.python.org/pep-0561/).
