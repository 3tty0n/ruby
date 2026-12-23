from __future__ import absolute_import

from rpyyarv import boot
from rpyyarv import gcroots
from rpyyarv import rubycall
from rpyyarv import value
from rpyyarv.rlib import dont_look_inside
from rpyyarv.dispatch.core import registry, record_class, Version
from rpyyarv.dispatch.trampoline import _record_ancestry, flush_trampoline_cache


@dont_look_inside
def define_scope(cbase, mid, super_v, flags):
    scope = boot.define_scope(cbase, rubycall.rid(mid), super_v, flags)
    adopt(scope)
    return scope


@dont_look_inside
def adopt(mod):
    kind = value.heap_type(mod)
    if kind == value.T_CLASS:
        boot.gc_register(mod)
        parent = boot.class_superclass(mod)
        if parent == 0 or value.is_immediate(parent):
            parent = value.core_class(value.C_OBJECT)
        record_class(mod, parent)
        _record_ancestry(boot.singleton_class(mod))
    elif kind == value.T_MODULE:
        registry.module_owned = True
        registry.modules[mod] = True
        registry.version = Version()
        flush_trampoline_cache()
        boot.gc_register(mod)
        gcroots.register_class(mod)
        _record_ancestry(boot.singleton_class(mod))
