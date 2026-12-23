from __future__ import absolute_import


from rpyyarv.boot._core import VALUE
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

dir_of = shim('dir_of', 'VALUE path', 'VALUE', """
    VALUE real = rb_funcall(rb_cFile, rb_intern("realpath"), 1, path);
    return rb_funcall(rb_cFile, rb_intern("dirname"), 1, real);""",
              otherwise='Qundef')
