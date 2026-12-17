"""One-model-at-a-time runtime holder.

At most one of SAM / Flan / BLIP stays resident: every ``ensure_*`` first
releases the other two. ``lock`` is public and held by callers during
generation (re-entrant, so callers may hold it across ``ensure_*`` calls).

Default loaders (``None``) resolve lazily inside ``ensure_*`` -- no
top-level imports of ``app.pipeline``/``app.chat``/``app.caption``/
``app.samload``, which avoids import cycles. The real loaders are
``samload.load_sam_generator`` and ``FlanReader.load`` /
``BlipCaptioner.load``, whose signatures take an optional device
(default ``"cpu"``, matching the defaults below); tests inject fakes.
"""

from __future__ import annotations

import gc
import inspect
import threading
from typing import Callable

Loader = Callable[[], object]

_UNSET = object()


_torch_mod = None
_torch_checked = False


def _clear_cuda_cache() -> None:
    global _torch_mod, _torch_checked
    if not _torch_checked:
        _torch_checked = True
        try:
            import torch

            _torch_mod = torch
        except ImportError:
            _torch_mod = None
    if _torch_mod is not None:
        _torch_mod.cuda.empty_cache()


def _call_loader(load: Callable, *args: object) -> object:
    """Call a class ``.load`` that may or may not accept a device arg."""
    try:
        params = inspect.signature(load).parameters
    except (TypeError, ValueError):
        return load(*args)
    takes_args = any(
        p.kind is inspect.Parameter.VAR_POSITIONAL for p in params.values()
    )
    positional = [
        p
        for p in params.values()
        if p.kind
        in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    ]
    if takes_args or positional:
        return load(*args)
    keyword_only = [
        p for p in params.values() if p.kind is inspect.Parameter.KEYWORD_ONLY
    ]
    if keyword_only and args:
        return load(**{keyword_only[0].name: args[0]})
    return load()


def _default_sam_loader() -> object:
    try:
        from .samload import load_sam_generator
    except ImportError:
        from .pipeline import load_sam_generator  # Task 4 may expose it here
    return load_sam_generator()


def _default_flan_loader() -> object:
    from .chat import FlanReader
    from .config import settings

    return _call_loader(FlanReader.load, settings.model_device)


def _default_blip_loader() -> object:
    from .caption import BlipCaptioner
    from .config import settings

    return _call_loader(BlipCaptioner.load, settings.model_device)


class ModelRuntime:
    def __init__(
        self,
        sam_loader: Loader | None = None,
        flan_loader: Loader | None = None,
        blip_loader: Loader | None = None,
    ) -> None:
        self._sam_loader = sam_loader
        self._flan_loader = flan_loader
        self._blip_loader = blip_loader
        self._sam: object = _UNSET
        self._flan: object = _UNSET
        self._blip: object = _UNSET
        self.lock = threading.RLock()

    # -- internals ---------------------------------------------------------

    def _drop(self, name: str) -> None:
        setattr(self, f"_{name}", _UNSET)
        gc.collect()
        _clear_cuda_cache()

    def _ensure(self, name: str, loader: Loader | None, default: Loader) -> object:
        with self.lock:
            current = getattr(self, f"_{name}")
            if current is not _UNSET:
                return current
            for other in ("sam", "flan", "blip"):
                if other != name:
                    self._drop(other)
            loaded = (loader or default)()
            setattr(self, f"_{name}", loaded)
            return loaded

    # -- SAM ----------------------------------------------------------------

    def ensure_sam(self) -> object:
        return self._ensure("sam", self._sam_loader, _default_sam_loader)

    def release_sam(self) -> None:
        with self.lock:
            self._drop("sam")

    @property
    def sam_active(self) -> bool:
        with self.lock:
            return self._sam is not _UNSET

    # -- Flan ---------------------------------------------------------------

    def ensure_flan(self) -> object:
        return self._ensure("flan", self._flan_loader, _default_flan_loader)

    def release_flan(self) -> None:
        with self.lock:
            self._drop("flan")

    # -- BLIP ---------------------------------------------------------------

    def ensure_blip(self) -> object:
        return self._ensure("blip", self._blip_loader, _default_blip_loader)

    def release_blip(self) -> None:
        with self.lock:
            self._drop("blip")

    # -- status -------------------------------------------------------------

    def status(self) -> dict[str, str | None]:
        with self.lock:
            return {
                "sam": "loaded" if self._sam is not _UNSET else None,
                "flan": "loaded" if self._flan is not _UNSET else None,
                "blip": "loaded" if self._blip is not _UNSET else None,
            }


runtime = ModelRuntime()
