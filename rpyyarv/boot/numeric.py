from __future__ import absolute_import


from rpyyarv.boot._core import VALUE
from rpyyarv.boot._shim import shim


int2inum = shim('int2inum', 'long n', 'VALUE', 'rb_int2inum(n)', raises=False)

float_new = shim('float_new', 'double d', 'VALUE', 'rb_float_new(d)',
                 raises=False)

range_new = shim('range_new', 'VALUE low, VALUE high, int excl', 'VALUE',
                 'rb_range_new(low, high, excl)', protect='Range.new')
