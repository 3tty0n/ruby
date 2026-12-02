"""load.c: require/load resolution and $LOADED_FEATURES."""
from __future__ import absolute_import

from rpython.rtyper.lltypesystem import lltype, rffi

from rpyyarv.boot._core import _ext, _v, VALUE, VALUEP, INTP
from rpyyarv.boot._shim import shim


rb_require_resolve = _ext('rpyyarv_require_resolve', [VALUE, VALUEP, INTP],
                          rffi.INT, reenters=True)


# Not rb_provide: rb_fstring_cstr keeps bytes the GC frees under it.
provide = shim('provide', 'VALUE path', 'void', '''
    rb_ary_push(rb_gv_get("$LOADED_FEATURES"),
                rb_str_new_frozen(rb_get_path(path)));''',
               protect='$LOADED_FEATURES')

absolute_path = shim('absolute_path', 'VALUE fname, VALUE base', 'VALUE',
                     'rb_file_absolute_path(fname, base)',
                     protect='File.absolute_path')


rb_dir_of = _ext('rpyyarv_dir_of', [VALUE], VALUE, reenters=True)


REQ_LOADED = 0
REQ_RB = 1
REQ_FOREIGN = 2


def dir_of(path):
    """dirname(realpath(path)); Qundef when the path has no realpath."""
    return rffi.cast(lltype.Signed, rb_dir_of(_v(path)))


def require_resolve(fname):
    """(REQ_*, expanded path VALUE); the path is 0 unless REQ_RB."""
    path = 0
    kind = REQ_FOREIGN
    with lltype.scoped_alloc(rffi.CArray(VALUE), 1) as out:
        out[0] = rffi.cast(VALUE, 0)
        with lltype.scoped_alloc(INTP.TO, 1) as state:
            state[0] = rffi.cast(rffi.INT, 0)
            kind = rffi.cast(lltype.Signed,
                             rb_require_resolve(_v(fname), out, state))
        path = rffi.cast(lltype.Signed, out[0])
    if kind != REQ_RB:
        return kind, 0
    return kind, path
