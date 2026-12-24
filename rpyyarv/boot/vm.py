from __future__ import absolute_import
import os

from rpython.rlib import rmmap
from rpython.rtyper.lltypesystem import lltype, rffi

from rpyyarv import host
from rpyyarv.boot.klass import singleton_class
from rpyyarv.boot._core import _ext, VALUE, VOIDP, INTP
from rpyyarv.boot._shim import callback, shim

ractor_class_p = shim('ractor_class_p', 'VALUE v', 'bool', 'v == rb_cRactor',
                      reenters=False, gc=False)

ractor_p = shim('ractor_p', 'VALUE v', 'bool',
                'rb_obj_is_kind_of(v, rb_cRactor)',
                reenters=False, gc=False)

vm_core = shim('vm_core', '', 'VALUE', 'rb_mRubyVMFrozenCore', raises=False)

vmcore_merge_ptr_in_place = shim('vmcore_merge_ptr_in_place', '', 'bool', '''
    VALUE args[3] = { rb_hash_new(), ID2SYM(rb_intern("k")), Qnil };
    return rb_funcallv(rb_mRubyVMFrozenCore, rb_intern("core#hash_merge_ptr"),
                       3, args) == args[0];''', raises=False)


thread_enter = callback('thread_enter', reenters=False, gc=False)
thread_leave = callback('thread_leave', reenters=False, gc=False)
gil_acquire = callback('gil_acquire', reenters=False, gc=False)
gil_release = callback('gil_release', reenters=False, gc=False)

activate_threads = _ext('rpyyarv_activate_threads', [], lltype.Void,
                        raises=False)

ractor_callback_p = shim('ractor_callback_p', '', 'bool',
                         'rpyyarv_ractor_callback_depth > 0',
                         reenters=False, gc=False)

native_ractors_p = shim('native_ractors_p', '', 'bool',
                        'rpyyarv_native_gc_disabled', reenters=False, gc=False)

native_ractors_poll = shim('rpyyarv_native_ractors_poll', 'VALUE waited',
                           'void', raises=False)

rb_boot = _ext('rpyyarv_boot', [rffi.INT, rffi.CCHARPP, INTP, rffi.INT],
               VOIDP, reenters=False)

cleanup = shim('rpyyarv_cleanup', 'int status', 'int', raises=False)

_run_node = shim('run_node', 'ptr node', 'int',
                 'ruby_run_node((void *)node)', raises=False)

rb_iseqw_new = _ext('rpyyarv_iseqw_new', [VOIDP], VALUE, reenters=False)

iseqw_iseq = shim('iseqw_iseq', 'VALUE iseqw', 'VALUE',
                  '*(VALUE *)RTYPEDDATA_DATA(iseqw)', reenters=False)

iseq_children = shim('rpyyarv_iseq_children', 'VALUE iseq', 'VALUE',
                     raises=False)

_cref_new = shim('rb_rpyyarv_cref_new', 'ptr outer, VALUE klass, flag by_eval',
                 'ptr', reenters=False)

_cref_refined = shim('rb_rpyyarv_cref_refined', 'ptr cref, VALUE refinements',
                     'ptr', reenters=False)


class _NativeCrefState(object):
    def __init__(self):
        self.top = 0


native_cref_state = _NativeCrefState()


top_self = shim('rpyyarv_top_self', '', 'VALUE', reenters=False)

constant_changed = callback('constant_changed', 'ID rid',
                            place='rb_rpyyarv_hooks.constant')
method_changed = callback('method_changed', 'VALUE klass, VALUE rid',
                          place='rb_rpyyarv_hooks.method')
cvar_changed = callback('cvar_changed', place='rb_rpyyarv_hooks.cvar')
alloc_changed = callback('alloc_changed', place='rb_rpyyarv_hooks.alloc')

fiber_park = callback('fiber_park', 'long key', 'ptr')
fiber_unpark = callback('fiber_unpark',
                        'long key, long stack_base, long stack_size', 'ptr')
fiber_born = callback('fiber_born',
                      'long key, long stack_base, long stack_size')
fiber_died = callback('fiber_died', 'long key', reenters=False)
fiber_mark = callback('fiber_mark', 'long key', reenters=False,
                      place='rb_rpyyarv_hooks.fiber_mark')
install_fibers = _ext('rpyyarv_install_fibers', [rffi.VOIDPP, rffi.VOIDPP],
                      lltype.Void, reenters=False)

set_guest_exit = shim('set_guest_exit', 'int status, VALUE v', 'void',
                      'guest_exit = status; guest_exit_value = v;',
                      reenters=False, gc=False)


def native_cref(cref):
    if cref is None:
        if native_cref_state.top == 0:
            native_cref_state.top = _cref_new(0, 0, False)
        return native_cref_state.top
    if cref.native != 0:
        return cref.native
    outer = native_cref(cref.outer)
    klass = cref.klass
    if cref.singleton:
        klass = singleton_class(klass)
    native = _cref_new(outer, klass, cref.by_eval)
    refs = cref.refinements
    if refs is not None and (cref.outer is None
                             or cref.outer.refinements is not refs):
        native = _cref_refined(native, refs.hash)
    cref.native = native
    return cref.native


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
    return [build[:cut] + '/lib', ext + '/common', build,
            ext + '/' + host.ARCH]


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
        n = rb_boot(rffi.cast(rffi.INT, len(argv)), c_argv, status,
                    rffi.cast(rffi.INT, rmmap.wants_huge_pages()))
        if not n:
            return 0, rffi.cast(lltype.Signed, status[0])
        node.ptr = n
        return rffi.cast(lltype.Signed, rb_iseqw_new(n)), 0


def run_node():
    return _run_node(node.ptr)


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
