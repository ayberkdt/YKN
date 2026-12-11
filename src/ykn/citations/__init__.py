"""Citation layer: metadata-only decorators, the reference store and the offline check.

Standard library only and no network (architecture/01_repository.md). This
``__init__`` imports nothing, so ``import ykn`` (which re-exports the three
decorators from :mod:`ykn.citations.scimeta`) stays cheap; import the store
and checks from their modules: :mod:`ykn.citations.store`,
:mod:`ykn.citations.check`, :mod:`ykn.citations.verify`.
"""
