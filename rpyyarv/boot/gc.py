from __future__ import absolute_import

from rpython.rtyper.lltypesystem import lltype, rffi

from rpyyarv.boot._core import (_ext, _v, VALUE, MARK_HOOK, HANDLE_MARK_HOOK,
                                nocollect)


rb_gc_set_mark_hook = _ext('rpyyarv_gc_set_mark_hook', [MARK_HOOK],
                           lltype.Void, reenters=False)


rb_gc_mark_value = _ext('rpyyarv_gc_mark_value', [VALUE], rffi.INT,
                        reenters=False, gc=False)


rb_gc_mark_maybe = _ext('rpyyarv_gc_mark_maybe', [VALUE], lltype.Void,
                        reenters=False, gc=False)


rb_atomic_mark_epoch = _ext('rpyyarv_atomic_mark_epoch', [], lltype.Signed,
                            reenters=False, gc=False)


rb_set_handle_mark = _ext('rpyyarv_set_handle_mark_callback',
                          [HANDLE_MARK_HOOK], lltype.Void, reenters=False)


rb_gc_start = _ext('rpyyarv_gc_start', [], lltype.Void, reenters=True,
                   raises=False)


rb_weak_class_p = _ext('rpyyarv_weak_class_p', [VALUE], rffi.INT,
                       reenters=False, gc=False)


rb_weak_class_add = _ext('rpyyarv_weak_class_add', [VALUE], lltype.Void,
                         reenters=False, gc=False)


CLASSES_GONE_HOOK = lltype.Ptr(lltype.FuncType([lltype.Signed], lltype.Void))


rb_set_classes_gone_hook = _ext('rpyyarv_set_classes_gone_hook',
                                [CLASSES_GONE_HOOK,
                                 lltype.Ptr(rffi.CArray(lltype.Signed))],
                                lltype.Void, reenters=True, raises=False)


rb_gone_class = _ext('rpyyarv_gone_class', [lltype.Signed], VALUE,
                     reenters=False, gc=False)


rb_pin_load_tree = _ext('rpyyarv_pin_load_tree', [VALUE], lltype.Void,
                        reenters=False)


rb_unpin_load_trees = _ext('rpyyarv_unpin_load_trees', [], lltype.Void,
                           reenters=False)


rb_gc_register = _ext('rpyyarv_gc_register_mark_object', [VALUE], lltype.Void, reenters=True,
                      raises=False)


rb_obj_written = _ext('rb_gc_writebarrier', [VALUE, VALUE], lltype.Void,
                      reenters=False, gc=False)


rb_wb_direct = _ext('rpyyarv_wb_direct', [], rffi.INT, reenters=False, gc=False)


rb_perm_root_add = _ext('rpyyarv_perm_root_add', [VALUE], lltype.Signed,
                        reenters=False, gc=False)


rb_perm_root_clear = _ext('rpyyarv_perm_root_clear', [lltype.Signed],
                          lltype.Void, reenters=False, gc=False)


rb_perm_root_count = _ext('rpyyarv_perm_root_count', [rffi.INT],
                          lltype.Signed, reenters=False, gc=False)


def obj_written(a, b):
    return rb_obj_written(_v(a), _v(b))


def wb_direct():
    return rffi.cast(lltype.Signed, rb_wb_direct()) != 0


def pin_load_tree(v):
    rb_pin_load_tree(_v(v))


def unpin_load_trees():
    rb_unpin_load_trees()


def gc_register(v):
    rb_gc_register(_v(v))


def gc_mark_value(v):
    return rffi.cast(lltype.Signed, rb_gc_mark_value(rffi.cast(VALUE, v))) != 0


def gc_mark_maybe(w):
    rb_gc_mark_maybe(rffi.cast(VALUE, w))


def atomic_mark_epoch():
    return rffi.cast(lltype.Signed, rb_atomic_mark_epoch())


def gc_start():
    rb_gc_start()


def set_mark_hook(fn):
    rb_gc_set_mark_hook(fn)


def weak_class_p(v):
    return rffi.cast(lltype.Signed, rb_weak_class_p(_v(v))) != 0


def weak_class_add(v):
    rb_weak_class_add(_v(v))


def set_classes_gone_hook(fn):
    rb_set_classes_gone_hook(fn, nocollect)


def gone_class(i):
    return rffi.cast(lltype.Signed, rb_gone_class(i))


def set_handle_mark(fn):
    rb_set_handle_mark(fn)


def perm_root_add(v):
    return rffi.cast(lltype.Signed, rb_perm_root_add(_v(v)))


def perm_root_clear(root):
    rb_perm_root_clear(root)


def perm_root_count(unbarriered):
    return rffi.cast(lltype.Signed,
                     rb_perm_root_count(rffi.cast(rffi.INT, unbarriered)))
