"""numeric.c: Integer, Float, and Range construction."""
from __future__ import absolute_import

from rpython.rtyper.lltypesystem import lltype, rffi

from rpyyarv.boot._core import _ext, VALUE, INTP
from rpyyarv.boot._shim import shim


int2inum = shim('int2inum', 'long n', 'VALUE', 'rb_int2inum(n)')

# Only for a double no flonum can hold: value.py encodes the rest itself.
float_new = shim('float_new', 'double d', 'VALUE', 'rb_float_new(d)')

rb_float_layout = _ext('rpyyarv_float_layout', [INTP], lltype.Void,
                       reenters=False, gc=False)

range_new = shim('range_new', 'VALUE low, VALUE high, int excl', 'VALUE',
                 'rb_range_new(low, high, excl)', protect='Range.new')


FLOAT_LAYOUT_N = 3


def float_layout():
    out = [0] * FLOAT_LAYOUT_N
    with lltype.scoped_alloc(INTP.TO, FLOAT_LAYOUT_N) as buf:
        rb_float_layout(buf)
        for i in range(FLOAT_LAYOUT_N):
            out[i] = rffi.cast(lltype.Signed, buf[i])
    return out
