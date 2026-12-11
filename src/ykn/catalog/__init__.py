"""Static catalog: scanner, builder and read-only discovery queries (ROADMAP P2.2-P2.5).

Standard library only. The catalog is built from source text with :mod:`ast`;
project code is never imported or run (SSS-PRV-004). Import the parts from
their modules: :mod:`ykn.catalog.scan`, :mod:`ykn.catalog.build`,
:mod:`ykn.catalog.query`.
"""
