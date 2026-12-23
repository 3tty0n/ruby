from __future__ import absolute_import

from rpython.rtyper.lltypesystem import lltype

from rpyyarv.boot._core import _ext, MARK_HOOK, HANDLE_MARK_HOOK
from rpyyarv.boot._shim import shim


CLASSES_GONE_HOOK = lltype.Ptr(lltype.FuncType([lltype.Signed], lltype.Void))

set_mark_hook = _ext('rpyyarv_gc_set_mark_hook', [MARK_HOOK], lltype.Void,
                     reenters=False)

set_handle_mark = _ext('rpyyarv_set_handle_mark_callback', [HANDLE_MARK_HOOK],
                       lltype.Void, reenters=False)

set_classes_gone_hook = _ext('rpyyarv_set_classes_gone_hook',
                             [CLASSES_GONE_HOOK], lltype.Void, raises=False)

gc_mark_value = shim('gc_mark_value', 'VALUE v', 'bool', """
    int promoted = RB_OBJ_PROMOTED_RAW(v) ? 1 : 0;
    rb_gc_mark(v);
    return promoted;""", reenters=False, gc=False)

gc_mark_maybe = shim('rb_gc_mark_maybe', 'VALUE v', 'void', reenters=False,
                     gc=False)

atomic_mark_epoch = shim('rpyyarv_atomic_mark_epoch', '', 'long',
                         reenters=False, gc=False)

gc_start = shim('gc_start', '', 'void', 'collect_guarded()', raises=False)

weak_class_p = shim('weak_class_p', 'VALUE k', 'bool', """
    VALUE o;
    if (SPECIAL_CONST_P(k) || !RB_TYPE_P(k, T_CLASS) ||
            !FL_TEST_RAW(k, FL_SINGLETON)) return 0;
    o = RCLASS_ATTACHED_OBJECT(k);
    return !RB_TYPE_P(o, T_CLASS) && !RB_TYPE_P(o, T_MODULE);""",
                    reenters=False, gc=False)

weak_class_add = shim('rpyyarv_weak_class_add', 'VALUE k', 'void',
                      reenters=False, gc=False)

gone_class = shim('gone_class', 'long i', 'VALUE', 'draining_classes[i]',
                  reenters=False, gc=False)

pin_load_tree = shim('pin_load_tree', 'VALUE v', 'void', 'pin_load_tree(v)',
                     reenters=False)

unpin_load_trees = shim('unpin_load_trees', '', 'void', 'load_len = 0',
                        reenters=False)

gc_register = shim('gc_register_mark_object', 'VALUE v', 'void',
                   'if (!SPECIAL_CONST_P(v)) rb_gc_register_mark_object(v);',
                   raises=False)

obj_written = shim('rb_gc_writebarrier', 'VALUE a, VALUE b', 'void',
                   reenters=False, gc=False)

wb_direct = shim('wb_direct', '', 'bool', """
#if USE_MODULAR_GC
    return 0;
#else
    return 1;
#endif""", reenters=False, gc=False)

perm_root_add = shim('rpyyarv_perm_root_add', 'VALUE v', 'long',
                     reenters=False, gc=False)

perm_root_clear = shim('rpyyarv_perm_root_clear', 'long root', 'void',
                       reenters=False, gc=False)

perm_root_count = shim(
    'perm_root_count', 'int unbarriered', 'long',
    'unbarriered ? perm_unbarriered.len : perm_barriered.len',
    reenters=False, gc=False)
