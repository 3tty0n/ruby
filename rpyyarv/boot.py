"""CRuby boot and ISeq handoff
"""

import os
import sys

from rpython.rlib.jit import elidable
from rpython.rtyper.lltypesystem import lltype, rffi
from rpython.translator.tool.cbuild import ExternalCompilationInfo

_HERE = os.path.dirname(os.path.abspath(__file__))
_TOP = os.path.dirname(_HERE)
_BUILD = os.environ.get('RPYYARV_BUILD', os.path.join(_TOP, 'build'))


def _arch_include_dir():
    base = os.path.join(_BUILD, '.ext', 'include')
    if os.path.isdir(base):
        for name in sorted(os.listdir(base)):
            cand = os.path.join(base, name)
            if os.path.exists(os.path.join(cand, 'ruby', 'config.h')):
                return cand
    raise RuntimeError(
        '%s not found. Build CRuby with --enable-shared first:\n'
        '    mkdir build && cd build\n'
        '    ../configure --enable-shared --disable-install-doc && make -j'
        % base)


def _libruby_name():
    for name in sorted(os.listdir(_BUILD)):
        for ext in ('.dylib', '.so'):
            if name.startswith('libruby.') and name.endswith(ext):
                if 'static' in name:
                    continue
                return name[len('lib'):-len(ext)]
    raise RuntimeError('no libruby shared library in %s' % _BUILD)


def _link_extra():
    flags = ['-Wl,-rpath,' + _BUILD]
    if sys.platform == 'darwin':
        # ld bakes in libruby's install prefix; `make relink` rewrites it after
        flags.append('-Wl,-headerpad_max_install_names')
    return flags


eci = ExternalCompilationInfo(
    includes=['ruby.h', 'boot_shim.h'],
    include_dirs=[os.path.join(_TOP, 'include'), _arch_include_dir(), _HERE],
    separate_module_files=[os.path.join(_HERE, 'boot_shim.c')],
    libraries=[_libruby_name()],
    library_dirs=[_BUILD],
    link_extra=_link_extra(),
)

# VALUE is uintptr_t. Only VALUEs cross this boundary
VALUE = rffi.UINTPTR_T
INTP = rffi.INTP
VOIDP = rffi.VOIDP


def _ext(name, args, result):
    return rffi.llexternal(name, args, result, compilation_info=eci)


rb_boot = _ext('rpyyarv_boot', [rffi.INT, rffi.CCHARPP, INTP], VOIDP)
rb_cleanup = _ext('rpyyarv_cleanup', [rffi.INT], rffi.INT)
rb_iseqw_new = _ext('rpyyarv_iseqw_new', [VOIDP], VALUE)
rb_call0 = _ext('rpyyarv_call0', [VALUE, rffi.CCHARP, INTP], VALUE)
rb_cstr = _ext('rpyyarv_cstr', [VALUE], rffi.CCHARP)
rb_inspect_cstr = _ext('rpyyarv_inspect_cstr', [VALUE], rffi.CCHARP)
rb_ary_len = _ext('rpyyarv_ary_len', [VALUE], rffi.LONG)
rb_ary_entry = _ext('rpyyarv_ary_entry', [VALUE, rffi.LONG], VALUE)
rb_is_array = _ext('rpyyarv_is_array', [VALUE], rffi.INT)
rb_is_symbol = _ext('rpyyarv_is_symbol', [VALUE], rffi.INT)
rb_is_fixnum = _ext('rpyyarv_is_fixnum', [VALUE], rffi.INT)
rb_is_float = _ext('rpyyarv_is_float', [VALUE], rffi.INT)
rb_is_string = _ext('rpyyarv_is_string', [VALUE], rffi.INT)
rb_is_hash = _ext('rpyyarv_is_hash', [VALUE], rffi.INT)
rb_is_nil = _ext('rpyyarv_is_nil', [VALUE], rffi.INT)
rb_is_true = _ext('rpyyarv_is_true', [VALUE], rffi.INT)
rb_is_false = _ext('rpyyarv_is_false', [VALUE], rffi.INT)
rb_num2long = _ext('rpyyarv_num2long', [VALUE], rffi.LONG)
rb_num2dbl = _ext('rpyyarv_num2dbl', [VALUE], rffi.DOUBLE)
rb_hash_aref = _ext('rpyyarv_hash_aref', [VALUE, rffi.CCHARP], VALUE)
rb_sym_cstr = _ext('rpyyarv_sym_cstr', [VALUE], rffi.CCHARP)
rb_format_fixed = _ext('rpyyarv_format_fixed',
                       [rffi.CCHARP, rffi.SIZE_T, rffi.INT, rffi.DOUBLE],
                       rffi.INT)
rb_gc_disable = _ext('rb_gc_disable', [], VALUE)
rb_gc_enable = _ext('rb_gc_enable', [], VALUE)
rb_get_argv = _ext('rb_get_argv', [], VALUE)
rb_str_to_fixnum = _ext('rpyyarv_str_to_fixnum',
                        [rffi.CCHARP, rffi.LONG, rffi.LONGP], rffi.INT)
rb_compile_file = _ext('rpyyarv_compile_file', [rffi.CCHARP, INTP], VALUE)
rb_require = _ext('rpyyarv_require', [rffi.CCHARP], rffi.INT)
rb_delegation_init = _ext('rpyyarv_delegation_init',
                          [VALUE, VALUE, VALUE, VALUE], VALUE)
rb_delegation_error = _ext('rpyyarv_delegation_error', [], rffi.CCHARP)
# CRuby never calls back into RPython here, so traces keep their heap caches
rb_intern = rffi.llexternal('rpyyarv_intern', [rffi.CCHARP], VALUE,
                            compilation_info=eci, releasegil=False)
rb_delegate_call = rffi.llexternal(
    'rpyyarv_call', [VALUE, VALUE, rffi.INT, VALUE, VALUE, VALUE], VALUE,
    compilation_info=eci, releasegil=False)
rb_callv = rffi.llexternal(
    'rpyyarv_callv', [VALUE, VALUE, rffi.INT, rffi.CArrayPtr(VALUE), VALUE],
    VALUE, compilation_info=eci, releasegil=False)
rb_direct_compile = _ext('rpyyarv_direct_compile',
                         [VALUE, VALUE, rffi.INT, VALUE, VALUE, VALUE], VALUE)
rb_direct_run = rffi.llexternal(
    'rpyyarv_direct_run',
    [VALUE, VALUE, VALUE, rffi.INT, VALUE, VALUE, VALUE], VALUE,
    compilation_info=eci, releasegil=False)
rb_direct_compilev = _ext(
    'rpyyarv_direct_compilev',
    [VALUE, VALUE, rffi.INT, rffi.CArrayPtr(VALUE)], VALUE)
rb_direct_runv = rffi.llexternal(
    'rpyyarv_direct_runv',
    [VALUE, VALUE, VALUE, rffi.INT, rffi.CArrayPtr(VALUE)], VALUE,
    compilation_info=eci, releasegil=False)
rb_direct_stale = _ext('rpyyarv_direct_stale', [], rffi.INT)


def _value_ext(name, args, result):
    return rffi.llexternal(name, args, result, compilation_info=eci,
                           releasegil=False)


rb_float_arg = _value_ext('rpyyarv_float_arg', [rffi.INT, rffi.DOUBLE], VALUE)
rb_integer_arg = _value_ext('rpyyarv_integer_arg', [rffi.INT, rffi.CCHARP],
                            VALUE)
rb_string_arg = _value_ext('rpyyarv_string_arg',
                           [rffi.INT, rffi.CCHARP, rffi.LONG, rffi.INT,
                            rffi.INT], VALUE)
rb_id2sym = _value_ext('rpyyarv_id2sym', [VALUE], VALUE)
rb_value_kind = _value_ext('rpyyarv_value_kind', [VALUE], rffi.INT)
rb_float_value = _value_ext('rpyyarv_float_value', [VALUE], rffi.DOUBLE)
rb_integer_cstr = _value_ext('rpyyarv_integer_cstr', [VALUE], rffi.CCHARP)
rb_string_len = _value_ext('rpyyarv_string_len', [VALUE], rffi.LONG)
rb_string_ptr = _value_ext('rpyyarv_string_ptr', [VALUE], rffi.CCHARP)
rb_encoding_name = _value_ext('rpyyarv_encoding_name', [VALUE], rffi.CCHARP)
rb_delegation_exception = _value_ext('rpyyarv_delegation_exception', [],
                                     VALUE)
rb_error_token = _value_ext('rpyyarv_error_token', [], rffi.LONG)
rb_const_get = _ext('rpyyarv_const_get', [VALUE, VALUE], VALUE)
rb_hold = _value_ext('rpyyarv_hold', [VALUE], rffi.LONG)
rb_held = _value_ext('rpyyarv_held', [rffi.LONG], VALUE)
rb_release = _value_ext('rpyyarv_release', [rffi.LONG], lltype.Void)
rb_proxy_arg = _value_ext('rpyyarv_proxy_arg', [rffi.INT, rffi.LONG, VALUE],
                          VALUE)
rb_argv = _value_ext('rpyyarv_argv', [], rffi.CArrayPtr(VALUE))
rb_proxy_class_new = _value_ext('rpyyarv_proxy_class_new', [], VALUE)
rb_proxy_handle = _value_ext('rpyyarv_proxy_handle', [VALUE], rffi.LONG)
rb_dropped_pop = _value_ext('rpyyarv_dropped_pop', [], rffi.LONG)
rb_set_callback_error = _value_ext('rpyyarv_set_callback_error',
                                   [rffi.CCHARP], lltype.Void)

# Once a proxy exists, CRuby may call back into RPython from any call
rb_reentrant_call = rffi.llexternal(
    'rpyyarv_call', [VALUE, VALUE, rffi.INT, VALUE, VALUE, VALUE], VALUE,
    compilation_info=eci, releasegil=False, random_effects_on_gcobjs=True)
rb_reentrant_direct_run = rffi.llexternal(
    'rpyyarv_direct_run',
    [VALUE, VALUE, VALUE, rffi.INT, VALUE, VALUE, VALUE], VALUE,
    compilation_info=eci, releasegil=False, random_effects_on_gcobjs=True)
rb_reentrant_direct_runv = rffi.llexternal(
    'rpyyarv_direct_runv',
    [VALUE, VALUE, VALUE, rffi.INT, rffi.CArrayPtr(VALUE)], VALUE,
    compilation_info=eci, releasegil=False, random_effects_on_gcobjs=True)
rb_reentrant_callv = rffi.llexternal(
    'rpyyarv_callv', [VALUE, VALUE, rffi.INT, rffi.CArrayPtr(VALUE), VALUE],
    VALUE, compilation_info=eci, releasegil=False,
    random_effects_on_gcobjs=True)
rb_call_with_block = rffi.llexternal(
    'rpyyarv_call_with_block',
    [VALUE, VALUE, rffi.INT, VALUE, VALUE, VALUE, VALUE], VALUE,
    compilation_info=eci, releasegil=False, random_effects_on_gcobjs=True)
CALLBACK = rffi.CCallback(
    [rffi.LONG, VALUE, rffi.INT, rffi.CArrayPtr(VALUE), VALUE, INTP], VALUE)
rb_set_callback = _ext('rpyyarv_set_callback', [CALLBACK], lltype.Void)


class RubyError(Exception):
    def __init__(self, mid):
        self.mid = mid


def call0(recv, mid):
    with lltype.scoped_alloc(INTP.TO, 1) as state:
        state[0] = rffi.cast(rffi.INT, 0)
        with rffi.scoped_str2charp(mid) as c_mid:
            v = rb_call0(recv, c_mid, state)
        if rffi.cast(lltype.Signed, state[0]) != 0:
            raise RubyError(mid)
        return v


def inspect(v):
    p = rb_inspect_cstr(v)
    if not p:
        return '<inspect failed>'
    return rffi.charp2str(p)


def is_array(v):
    return rffi.cast(lltype.Signed, rb_is_array(v)) != 0


def is_symbol(v):
    return rffi.cast(lltype.Signed, rb_is_symbol(v)) != 0


def is_fixnum(v):
    return rffi.cast(lltype.Signed, rb_is_fixnum(v)) != 0


def is_float(v):
    return rffi.cast(lltype.Signed, rb_is_float(v)) != 0


def is_string(v):
    return rffi.cast(lltype.Signed, rb_is_string(v)) != 0


def is_hash(v):
    return rffi.cast(lltype.Signed, rb_is_hash(v)) != 0


def is_nil(v):
    return rffi.cast(lltype.Signed, rb_is_nil(v)) != 0


def is_true(v):
    return rffi.cast(lltype.Signed, rb_is_true(v)) != 0


def is_false(v):
    return rffi.cast(lltype.Signed, rb_is_false(v)) != 0


def num2long(v):
    return rffi.cast(lltype.Signed, rb_num2long(v))


def num2dbl(v):
    return rb_num2dbl(v)


def ary_len(v):
    return rffi.cast(lltype.Signed, rb_ary_len(v))


def ary_entry(v, i):
    return rb_ary_entry(v, rffi.cast(rffi.LONG, i))


def hash_aref(hash_v, key):
    with rffi.scoped_str2charp(key) as c_key:
        return rb_hash_aref(hash_v, c_key)


def str_of(v):
    p = rb_cstr(v)
    if not p:
        raise RubyError('to_s')
    return rffi.charp2str(p)


def sym_of(v):
    p = rb_sym_cstr(v)
    if not p:
        raise RubyError('id2name')
    return rffi.charp2str(p)


def format_fixed(x, precision):
    prec = rffi.cast(rffi.INT, precision)
    n = rffi.cast(lltype.Signed, rb_format_fixed(
        lltype.nullptr(rffi.CCHARP.TO), rffi.cast(rffi.SIZE_T, 0), prec, x))
    buf = lltype.malloc(rffi.CCHARP.TO, n + 1, flavor='raw')
    try:
        rb_format_fixed(buf, rffi.cast(rffi.SIZE_T, n + 1), prec, x)
        return rffi.charpsize2str(buf, n)
    finally:
        lltype.free(buf, flavor='raw')


def str_to_fixnum(s):
    with lltype.scoped_alloc(rffi.LONGP.TO, 1) as out:
        out[0] = rffi.cast(rffi.LONG, 0)
        with rffi.scoped_str2charp(s) as c_s:
            status = rb_str_to_fixnum(c_s, rffi.cast(rffi.LONG, len(s)), out)
        return (rffi.cast(lltype.Signed, status),
                rffi.cast(lltype.Signed, out[0]))


def compile_file(path):
    with lltype.scoped_alloc(INTP.TO, 1) as state:
        state[0] = rffi.cast(rffi.INT, 0)
        with rffi.scoped_str2charp(path) as c_path:
            v = rb_compile_file(c_path, state)
        if rffi.cast(lltype.Signed, state[0]) != 0:
            raise RubyError('compile_file')
        return v


def require(path):
    with rffi.scoped_str2charp(path) as c_path:
        state = rffi.cast(lltype.Signed, rb_require(c_path))
    if state != 0:
        raise RubyError('require')


def boot(argv):
    """Return (iseqw, status). iseqw is 0 when there is no ISeq to run."""
    # Never freed: ruby_sysinit stores this pointer in origarg (ruby.c)
    # and uses it for the process lifetime ($0, dladdr checks).
    c_argv = rffi.liststr2charpp(argv)
    with lltype.scoped_alloc(INTP.TO, 1) as status:
        status[0] = rffi.cast(rffi.INT, 0)
        n = rb_boot(rffi.cast(rffi.INT, len(argv)), c_argv, status)
        if not n:
            return rffi.cast(VALUE, 0), rffi.cast(lltype.Signed, status[0])
        return rb_iseqw_new(n), 0


def cleanup(status):
    return rffi.cast(lltype.Signed, rb_cleanup(rffi.cast(rffi.INT, status)))


def delegation_init(qfalse, qnil, qtrue, qundef):
    return rffi.cast(lltype.Signed, rb_delegation_init(
        rffi.cast(VALUE, qfalse), rffi.cast(VALUE, qnil),
        rffi.cast(VALUE, qtrue), rffi.cast(VALUE, qundef)))


def intern_id(name):
    with rffi.scoped_str2charp(name) as c_name:
        return rffi.cast(lltype.Signed, rb_intern(c_name))


def delegate_call(recv, mid, argc, a0, a1, a2, reentrant=False):
    """recv.mid(a0, ...) on CRuby, every VALUE as a word."""
    if reentrant:
        return rffi.cast(lltype.Signed, rb_reentrant_call(
            rffi.cast(VALUE, recv), rffi.cast(VALUE, mid),
            rffi.cast(rffi.INT, argc), rffi.cast(VALUE, a0),
            rffi.cast(VALUE, a1), rffi.cast(VALUE, a2)))
    return rffi.cast(lltype.Signed, rb_delegate_call(
        rffi.cast(VALUE, recv), rffi.cast(VALUE, mid),
        rffi.cast(rffi.INT, argc), rffi.cast(VALUE, a0),
        rffi.cast(VALUE, a1), rffi.cast(VALUE, a2)))


def call_with_block(recv, mid, argc, a0, a1, a2, block):
    return rffi.cast(lltype.Signed, rb_call_with_block(
        rffi.cast(VALUE, recv), rffi.cast(VALUE, mid),
        rffi.cast(rffi.INT, argc), rffi.cast(VALUE, a0),
        rffi.cast(VALUE, a1), rffi.cast(VALUE, a2), rffi.cast(VALUE, block)))


@elidable
def argv_slots():
    return rb_argv()


def set_arg(i, v):
    argv_slots()[i] = rffi.cast(VALUE, v)


def callv(recv, mid, argc, block, reentrant=False):
    """recv.mid on CRuby with the argc arguments set_arg laid out."""
    if reentrant:
        return rffi.cast(lltype.Signed, rb_reentrant_callv(
            rffi.cast(VALUE, recv), rffi.cast(VALUE, mid),
            rffi.cast(rffi.INT, argc), argv_slots(), rffi.cast(VALUE, block)))
    return rffi.cast(lltype.Signed, rb_callv(
        rffi.cast(VALUE, recv), rffi.cast(VALUE, mid),
        rffi.cast(rffi.INT, argc), argv_slots(), rffi.cast(VALUE, block)))


def delegation_error():
    p = rb_delegation_error()
    if not p:
        return '<inspect failed>'
    return rffi.charp2str(p)


def direct_compile(recv, mid, argc, a0, a1, a2):
    return rffi.cast(lltype.Signed, rb_direct_compile(
        rffi.cast(VALUE, recv), rffi.cast(VALUE, mid),
        rffi.cast(rffi.INT, argc), rffi.cast(VALUE, a0),
        rffi.cast(VALUE, a1), rffi.cast(VALUE, a2)))


def direct_run(entry, recv, mid, argc, a0, a1, a2, reentrant=False):
    if reentrant:
        return rffi.cast(lltype.Signed, rb_reentrant_direct_run(
            rffi.cast(VALUE, entry), rffi.cast(VALUE, recv),
            rffi.cast(VALUE, mid), rffi.cast(rffi.INT, argc),
            rffi.cast(VALUE, a0), rffi.cast(VALUE, a1),
            rffi.cast(VALUE, a2)))
    return rffi.cast(lltype.Signed, rb_direct_run(
        rffi.cast(VALUE, entry), rffi.cast(VALUE, recv),
        rffi.cast(VALUE, mid), rffi.cast(rffi.INT, argc),
        rffi.cast(VALUE, a0), rffi.cast(VALUE, a1), rffi.cast(VALUE, a2)))


def direct_compilev(recv, mid, argc):
    return rffi.cast(lltype.Signed, rb_direct_compilev(
        rffi.cast(VALUE, recv), rffi.cast(VALUE, mid),
        rffi.cast(rffi.INT, argc), argv_slots()))


def direct_runv(entry, recv, mid, argc, reentrant=False):
    if reentrant:
        return rffi.cast(lltype.Signed, rb_reentrant_direct_runv(
            rffi.cast(VALUE, entry), rffi.cast(VALUE, recv),
            rffi.cast(VALUE, mid), rffi.cast(rffi.INT, argc), argv_slots()))
    return rffi.cast(lltype.Signed, rb_direct_runv(
        rffi.cast(VALUE, entry), rffi.cast(VALUE, recv),
        rffi.cast(VALUE, mid), rffi.cast(rffi.INT, argc), argv_slots()))


def direct_stale():
    return rffi.cast(lltype.Signed, rb_direct_stale()) != 0


def float_arg(slot, x):
    return rffi.cast(lltype.Signed, rb_float_arg(rffi.cast(rffi.INT, slot), x))


def integer_arg(slot, decimal):
    with rffi.scoped_str2charp(decimal) as c_decimal:
        return rffi.cast(lltype.Signed, rb_integer_arg(
            rffi.cast(rffi.INT, slot), c_decimal))


def string_arg(slot, s, binary, frozen):
    with rffi.scoped_nonmovingbuffer(s) as buf:
        return rffi.cast(lltype.Signed, rb_string_arg(
            rffi.cast(rffi.INT, slot), buf, len(s),
            rffi.cast(rffi.INT, binary), rffi.cast(rffi.INT, frozen)))


def id2sym(ident):
    return rffi.cast(lltype.Signed, rb_id2sym(rffi.cast(VALUE, ident)))


def value_kind(v):
    return rffi.cast(lltype.Signed, rb_value_kind(rffi.cast(VALUE, v)))


def float_value(v):
    return rb_float_value(rffi.cast(VALUE, v))


def integer_str(v):
    return rffi.charp2str(rb_integer_cstr(rffi.cast(VALUE, v)))


def string_value(v):
    value = rffi.cast(VALUE, v)
    length = rffi.cast(lltype.Signed, rb_string_len(value))
    return rffi.charpsize2str(rb_string_ptr(value), length)


def encoding_name(v):
    return rffi.charp2str(rb_encoding_name(rffi.cast(VALUE, v)))


def symbol_name(v):
    return sym_of(rffi.cast(VALUE, v))


def hold(v):
    return rffi.cast(lltype.Signed, rb_hold(rffi.cast(VALUE, v)))


def held(i):
    return rffi.cast(lltype.Signed, rb_held(i))


def release(i):
    rb_release(i)


def proxy_arg(slot, handle, klass):
    return rffi.cast(lltype.Signed, rb_proxy_arg(rffi.cast(rffi.INT, slot),
                                                 handle,
                                                 rffi.cast(VALUE, klass)))


def proxy_class_new():
    return rffi.cast(lltype.Signed, rb_proxy_class_new())


def proxy_handle(v):
    return rffi.cast(lltype.Signed, rb_proxy_handle(rffi.cast(VALUE, v)))


def dropped_pop():
    return rffi.cast(lltype.Signed, rb_dropped_pop())


def _callback(handle, mid, argc, argv, block, status):
    from rpyyarv import delegation
    n = rffi.cast(lltype.Signed, argc)
    args = []
    i = 0
    while i < n:
        args.append(rffi.cast(lltype.Signed, argv[i]))
        i += 1
    code, v = delegation.callback(rffi.cast(lltype.Signed, handle),
                                  rffi.cast(lltype.Signed, mid), n, args,
                                  rffi.cast(lltype.Signed, block))
    if code == delegation.CALLBACK_ERROR:
        with rffi.scoped_str2charp(delegation.state.callback_error) as msg:
            rb_set_callback_error(msg)
    status[0] = rffi.cast(rffi.INT, code)
    return rffi.cast(VALUE, v)


def install_callback():
    rb_set_callback(rffi.llhelper(CALLBACK, _callback))


def const_get(cbase, ident):
    return rffi.cast(lltype.Signed, rb_const_get(rffi.cast(VALUE, cbase),
                                                 rffi.cast(VALUE, ident)))


def delegation_exception():
    return rffi.cast(lltype.Signed, rb_delegation_exception())


def error_token():
    return rffi.cast(lltype.Signed, rb_error_token())
