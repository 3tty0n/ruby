from __future__ import absolute_import

from rpython.rtyper.lltypesystem import lltype, rffi

from rpyyarv.boot._core import _ext, _v, VALUE
from rpyyarv.boot._shim import shim


require_begin = shim('require_begin', 'VALUE fname', 'VALUE',
                     'rb_rpyyarv_require_begin(fname)', protect='require',
                     reenters=True)

require_end = shim('require_end', 'VALUE ticket, int loaded', 'void',
                   'rb_rpyyarv_require_end(ticket, loaded)',
                   protect='require', reenters=True)

absolute_path = shim('absolute_path', 'VALUE fname, VALUE base', 'VALUE',
                     'rb_file_absolute_path(fname, base)',
                     protect='File.absolute_path')


rb_dir_of = _ext('rpyyarv_dir_of', [VALUE], VALUE, reenters=True,
                 raises=False)


def dir_of(path):
    return rffi.cast(lltype.Signed, rb_dir_of(_v(path)))
