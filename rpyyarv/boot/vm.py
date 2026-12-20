from __future__ import absolute_import
import os

from rpython.rtyper.lltypesystem import lltype, rffi

from rpyyarv.boot.klass import singleton_class
from rpyyarv.boot._core import (_ext, _v, VALUE, VOIDP, INTP, _ARCH,
                                CONST_HOOK, METHOD_HOOK, FIBER_SAVE_HOOK,
                                FIBER_ARRIVE_HOOK, FIBER_BORN_HOOK,
                                FIBER_KEY_HOOK, THREAD_HOOK)
from rpyyarv.boot._shim import shim

ractor_class_p = shim('ractor_class_p', 'VALUE v', 'bool', 'v == rb_cRactor',
                      reenters=False, gc=False)

ractor_p = shim('ractor_p', 'VALUE v', 'bool',
                'rb_obj_is_kind_of(v, rb_cRactor)',
                reenters=False, gc=False)

vm_core = shim('vm_core', '', 'VALUE', 'rb_mRubyVMFrozenCore')

vmcore_merge_ptr_in_place = shim('vmcore_merge_ptr_in_place', '', 'bool', '''
    VALUE args[3] = { rb_hash_new(), ID2SYM(rb_intern("k")), Qnil };
    return rb_funcallv(rb_mRubyVMFrozenCore, rb_intern("core#hash_merge_ptr"),
                       3, args) == args[0];''')


rb_set_thread_callbacks = _ext('rpyyarv_set_thread_callbacks',
                               [THREAD_HOOK, THREAD_HOOK,
                                THREAD_HOOK, THREAD_HOOK], lltype.Void,
reenters=False)


rb_activate_threads = _ext('rpyyarv_activate_threads', [], lltype.Void,
                           reenters=True)


rb_ractor_callback_p = _ext('rpyyarv_ractor_callback_p', [], rffi.INT,
                            reenters=False, gc=False)


rb_native_ractors_p = _ext('rpyyarv_native_ractors_p', [], rffi.INT,
                           reenters=False, gc=False)


rb_native_ractors_poll = _ext('rpyyarv_native_ractors_poll', [VALUE],
                              lltype.Void, reenters=True)


rb_boot = _ext('rpyyarv_boot', [rffi.INT, rffi.CCHARPP, INTP], VOIDP,
               reenters=False)


rb_cleanup = _ext('rpyyarv_cleanup', [rffi.INT], rffi.INT, reenters=True)


rb_run_node = _ext('rpyyarv_run_node', [VOIDP], rffi.INT, reenters=True)


rb_iseqw_new = _ext('rpyyarv_iseqw_new', [VOIDP], VALUE, reenters=False)


rb_iseqw_ptr = _ext('rpyyarv_iseqw_ptr', [VALUE], VOIDP, reenters=False)


rb_iseqw_children = _ext('rpyyarv_iseqw_children', [VALUE], VALUE,
                         reenters=True)


rb_iseqw_child_index = _ext('rpyyarv_iseqw_child_index',
                            [VALUE, VALUE, rffi.LONG], rffi.LONG,
                            reenters=True)


rb_cref_new = _ext('rb_rpyyarv_cref_new', [VOIDP, VALUE, rffi.INT], VOIDP,
                   reenters=False)

rb_cref_refined = _ext('rb_rpyyarv_cref_refined', [VOIDP, VALUE], VOIDP,
                       reenters=False)


class _NativeCrefState(object):
    def __init__(self):
        self.top = 0


native_cref_state = _NativeCrefState()


rb_top_self = _ext('rpyyarv_top_self', [], VALUE, reenters=False)


rb_set_const_hook = _ext('rpyyarv_set_const_hook', [CONST_HOOK], lltype.Void,
                         reenters=False)


rb_fiber_killed_value = _ext('rpyyarv_fiber_killed_value', [], VALUE,
                             reenters=False, gc=False)


rb_rethrow_if_fiber_kill = _ext('rpyyarv_rethrow_if_fiber_kill', [VALUE],
                                rffi.INT, reenters=False)


rb_set_fiber_hooks = _ext('rpyyarv_set_fiber_hooks',
                          [FIBER_SAVE_HOOK, FIBER_ARRIVE_HOOK, FIBER_BORN_HOOK,
                           FIBER_KEY_HOOK, FIBER_KEY_HOOK, VOIDP, VOIDP],
                          lltype.Void,
reenters=False)


rb_set_method_hook = _ext('rpyyarv_set_method_hook', [METHOD_HOOK],
                          lltype.Void, reenters=False)


rb_set_cvar_hook = _ext('rpyyarv_set_cvar_hook', [THREAD_HOOK],
                        lltype.Void, reenters=False)


rb_set_alloc_hook = _ext('rpyyarv_set_alloc_hook', [THREAD_HOOK],
                         lltype.Void, reenters=False)


rb_set_block_unwind = _ext('rpyyarv_set_block_unwind', [], lltype.Void,
                           reenters=False)


rb_set_block_jumptag = _ext('rpyyarv_set_block_jumptag', [], lltype.Void,
                            reenters=False)


rb_set_block_raise = _ext('rpyyarv_set_block_raise', [VALUE], lltype.Void,
                          reenters=False)


rb_bop_mask = _ext('rpyyarv_bop_mask', [INTP], VALUE, reenters=True)


rb_current_receiver = _ext('rpyyarv_current_receiver', [], VALUE,
                           reenters=True)


def top_self():
    return rffi.cast(lltype.Signed, rb_top_self())


def iseqw_ptr(iseqw):
    return rffi.cast(lltype.Signed, rb_iseqw_ptr(_v(iseqw)))


def iseqw_children(iseqw):
    return rffi.cast(lltype.Signed, rb_iseqw_children(_v(iseqw)))


def iseqw_child_index(children, ary, hint):
    return rffi.cast(lltype.Signed,
                     rb_iseqw_child_index(_v(children), _v(ary),
                                          rffi.cast(rffi.LONG, hint)))


def native_cref(cref):
    if cref is None:
        if native_cref_state.top == 0:
            native_cref_state.top = rffi.cast(
                lltype.Signed,
                rb_cref_new(lltype.nullptr(rffi.VOIDP.TO), _v(0),
                            rffi.cast(rffi.INT, 0)))
        return native_cref_state.top
    if cref.native != 0:
        return cref.native
    outer = native_cref(cref.outer)
    klass = cref.klass
    if cref.singleton:
        klass = singleton_class(klass)
    native = rb_cref_new(rffi.cast(rffi.VOIDP, outer), _v(klass),
                         rffi.cast(rffi.INT, 1 if cref.by_eval else 0))
    refs = cref.refinements
    if refs is not None and (cref.outer is None
                             or cref.outer.refinements is not refs):
        native = rb_cref_refined(native, _v(refs.hash))
    cref.native = rffi.cast(lltype.Signed, native)
    return cref.native


def current_receiver():
    return rffi.cast(lltype.Signed, rb_current_receiver())


def set_block_unwind():
    rb_set_block_unwind()


def set_block_jumptag():
    rb_set_block_jumptag()


def set_block_raise(exc):
    rb_set_block_raise(_v(exc))


def set_thread_callbacks(enter, leave, acquire, release):
    rb_set_thread_callbacks(enter, leave, acquire, release)


def activate_threads():
    rb_activate_threads()


def ractor_callback_p():
    return rffi.cast(lltype.Signed, rb_ractor_callback_p()) != 0


def native_ractors_p():
    return rffi.cast(lltype.Signed, rb_native_ractors_p()) != 0


def native_ractors_poll(waited):
    rb_native_ractors_poll(_v(waited))


def bop_mask():
    with lltype.scoped_alloc(INTP.TO, 1) as count:
        count[0] = rffi.cast(rffi.INT, 0)
        v = rffi.cast(lltype.Signed, rb_bop_mask(count))
        return rffi.cast(lltype.Signed, count[0]), v


def fiber_killed_value():
    return rffi.cast(lltype.Signed, rb_fiber_killed_value())


def rethrow_if_fiber_kill(v):
    rb_rethrow_if_fiber_kill(_v(v))


def set_fiber_hooks(park, unpark, born, died, mark, base_slot, top_slot):
    rb_set_fiber_hooks(park, unpark, born, died, mark, base_slot, top_slot)


def set_const_hook(fn):
    rb_set_const_hook(fn)


def set_method_hook(fn):
    rb_set_method_hook(fn)


def set_cvar_hook(fn):
    rb_set_cvar_hook(fn)


def set_alloc_hook(fn):
    rb_set_alloc_hook(fn)


class _Node(object):
    def __init__(self):
        self.ptr = lltype.nullptr(VOIDP.TO)


node = _Node()


def _uninstalled_dirs():
    build = os.environ.get('RPYYARV_BUILD')
    if build is None or build == '':
        return []
    cut = build.rfind('/')
    if cut <= 0:
        return []
    ext = build + '/.ext'
    return [build[:cut] + '/lib', ext + '/common', build, ext + '/' + _ARCH]


def _boot_argv(argv):
    args = [argv[0]]
    if os.environ.get('RPYYARV_GEMS') != '1':
        args.append('--disable-gems')
    for d in _uninstalled_dirs():
        args.append('-I' + d)
    return args + argv[1:]


def boot(argv):
    argv = _boot_argv(argv)
    c_argv = rffi.liststr2charpp(argv)
    with lltype.scoped_alloc(INTP.TO, 1) as status:
        status[0] = rffi.cast(rffi.INT, 0)
        n = rb_boot(rffi.cast(rffi.INT, len(argv)), c_argv, status)
        if not n:
            return 0, rffi.cast(lltype.Signed, status[0])
        node.ptr = n
        return rffi.cast(lltype.Signed, rb_iseqw_new(n)), 0


def run_node():
    return rffi.cast(lltype.Signed, rb_run_node(node.ptr))


def cleanup(status):
    return rffi.cast(lltype.Signed, rb_cleanup(rffi.cast(rffi.INT, status)))


_projections = []


def _watch(klass, names):
    start = len(_projections)
    for name in names:
        _projections.append('((rb_method_basic_definition_p(rb_c%s, rb_intern("%s")) && '
                            '!rb_rpyyarv_refined_p(rb_c%s, rb_intern("%s"))) << %d)'
                            % (klass, name, klass, name, len(_projections)))
    return start


_measurements = ['length', 'size', 'empty?']
STRING_MEASURE = _watch('String', _measurements)
HASH_MEASURE = _watch('Hash', _measurements)
ARRAY_FIRST = _watch('Array', ['first'])
ARRAY_LAST = _watch('Array', ['last'])
projection_mask = shim('projection_mask', '', 'int', ' | '.join(_projections))

host_caller = shim('host_caller', '', 'VALUE', '''
    const rb_thread_t *th = (const rb_thread_t *)RTYPEDDATA_GET_DATA(rb_thread_current());
    const rb_execution_context_t *ec = th->ec;
    const rb_control_frame_t *cfp = ec->cfp;
    const rb_control_frame_t *end = RUBY_VM_END_CONTROL_FRAME(ec);
    if (VM_FRAME_TYPE(cfp) == VM_FRAME_MAGIC_IFUNC &&
        imemo_type_p(cfp->ep[VM_ENV_DATA_INDEX_ME_CREF], imemo_ment))
        return cfp->ep[VM_ENV_DATA_INDEX_ME_CREF] | 1;
    for (;;) {
        VALUE v;
        cfp = RUBY_VM_PREVIOUS_CONTROL_FRAME(cfp);
        if (!RUBY_VM_VALID_CONTROL_FRAME_P(cfp, end)) return 4;
        switch (VM_FRAME_TYPE(cfp)) {
          case VM_FRAME_MAGIC_IFUNC:
            if (((const struct vm_ifunc *)cfp->iseq)->func ==
                    (rb_block_call_func_t)block_yielder) return 2;
            continue;
          case VM_FRAME_MAGIC_CFUNC:
          case VM_FRAME_MAGIC_METHOD:
            v = cfp->ep[VM_ENV_DATA_INDEX_ME_CREF];
            if (!imemo_type_p(v, imemo_ment)) return 6;
            if (((const rb_callable_method_entry_t *)v)->def->type ==
                    VM_METHOD_TYPE_CFUNC &&
                ((const rb_callable_method_entry_t *)v)->def->body.cfunc.func ==
                    (void *)rpyyarv_trampoline) return 1;
            return v;
          case VM_FRAME_MAGIC_BLOCK:
            continue;
          default:
            return 8;
        }
    }''', reenters=False, gc=False)

entry_called_id = shim(
    'entry_called_id', 'VALUE cme', 'VALUE',
    '(VALUE)((const rb_callable_method_entry_t *)cme)->called_id',
    reenters=False, gc=False)

entry_is_cfunc = shim(
    'entry_is_cfunc', 'VALUE cme', 'bool',
    '((const rb_callable_method_entry_t *)cme)->def->type == VM_METHOD_TYPE_CFUNC',
    reenters=False, gc=False)
