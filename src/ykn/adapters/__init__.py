"""Adapters to third-party formats and services (architecture/01_repository.md).

Nothing here is imported by the lower layers. :mod:`ykn.adapters.http` is the
only module of the package that opens a network connection, and only when a
command that carries ``--online`` calls it.
"""
