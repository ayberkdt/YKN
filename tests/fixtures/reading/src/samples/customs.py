"""Beds of grains: two functions compute what they say, and one has a turned sign."""


def flow_through(voidage, D):
    r"""Permeability of a bed.

    .. math::
        k = \frac{\epsilon^3 D^2}{150 (1 - \epsilon)^2}
    """
    return voidage**3 * D**2 / (150 * (1 - voidage) ** 2)


def hydraulic_diameter(voidage, D):
    r"""Hydraulic diameter of a bed.

    .. math::
        D_h = \frac{2 \epsilon D}{3 (1 - \epsilon)}
    """
    return 2 * voidage * D / (3 * (1 - voidage))


def surface(voidage, sphericity, D):
    r"""Surface of the grains in a volume.

    .. math::
        a = \frac{6 (1 - \epsilon)}{\Phi_s D}
    """
    return 6 * (1 + voidage) / (sphericity * D)
