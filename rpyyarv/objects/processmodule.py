from rpyyarv import symbols
from rpyyarv.error import UnsupportedOperation
from rpyyarv.methods import W_CFunc
from rpyyarv.objects.float import W_Float
from rpyyarv.objects.symbol import W_Symbol
from rpyyarv.objects.transparent import (W_Integer, describe_conversion,
                                         newint, w_nil)
from rpyyarv.rlib import now_ns

CLOCK_MONOTONIC = 1
INT_UNITS = {'nanosecond': 1, 'microsecond': 1000, 'millisecond': 1000000,
             'second': 1000000000}
FLOAT_UNITS = {'float_microsecond': 1e3, 'float_millisecond': 1e6,
               'float_second': 1e9}


class W_ClockGettime(W_CFunc):
    def call(self, w_recv, args_w, w_block):
        if not 1 <= len(args_w) <= 2:
            raise UnsupportedOperation(
                'wrong number of arguments (given %d, expected 1..2)'
                % len(args_w))
        w_clock = args_w[0]
        if not isinstance(w_clock, W_Integer):
            raise UnsupportedOperation(
                'no implicit conversion of %s into Integer'
                % describe_conversion(w_clock))
        if w_clock.int_w() != CLOCK_MONOTONIC:
            raise UnsupportedOperation(
                'clock_gettime of clock %s is not supported yet'
                % w_clock.repr())
        w_unit = args_w[1] if len(args_w) == 2 else w_nil
        if w_unit is w_nil:
            unit = 'float_second'
        elif isinstance(w_unit, W_Symbol):
            unit = symbols.name_of(w_unit.mid)
        else:
            raise UnsupportedOperation('unexpected unit: %s'
                                       % w_unit.to_s_str())
        ns = now_ns()
        if unit in INT_UNITS:
            return newint(ns // INT_UNITS[unit])
        if unit in FLOAT_UNITS:
            return W_Float(float(ns) / FLOAT_UNITS[unit])
        raise UnsupportedOperation('unexpected unit: %s' % unit)


def install(w_module):
    mid = symbols.intern('clock_gettime')
    w_module.singleton_class().add_method(mid, W_ClockGettime(mid, -1))
    w_module.set_const(symbols.intern('CLOCK_MONOTONIC'),
                       newint(CLOCK_MONOTONIC))
