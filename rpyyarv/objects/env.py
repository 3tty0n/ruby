"""ENV, an Object with singleton methods over the process environment."""

import os

from rpyyarv import symbols
from rpyyarv.error import UnsupportedOperation
from rpyyarv.methods import W_CFunc
from rpyyarv.objects.instance import W_Object
from rpyyarv.objects.klass import W_Class, w_object_class
from rpyyarv.objects.string import W_String
from rpyyarv.objects.transparent import describe_conversion, newbool, w_nil

w_env_singleton = W_Class('#<Class:#<Object>>', w_object_class)


class W_Env(W_Object):
    def lookup_class(self):
        return w_env_singleton

    def to_s_str(self):
        return 'ENV'

    def repr(self):
        return 'ENV'


def _name(w_name):
    if not isinstance(w_name, W_String):
        raise UnsupportedOperation('no implicit conversion of %s into String'
                                   % describe_conversion(w_name))
    return w_name.str_w()


def _value(name):
    value = os.environ.get(name)
    if value is None:
        return w_nil
    return W_String(value, frozen=True)


class W_EnvAref(W_CFunc):
    def call(self, w_recv, args_w, w_block):
        return _value(_name(args_w[0]))


class W_EnvFetch(W_CFunc):
    def call(self, w_recv, args_w, w_block):
        from rpyyarv import interp
        if len(args_w) < 1 or len(args_w) > 2:
            raise UnsupportedOperation(
                "wrong number of arguments to 'fetch' (given %d, expected "
                "1..2)" % len(args_w))
        name = _name(args_w[0])
        w_value = _value(name)
        if w_value is not w_nil:
            return w_value
        if w_block is not None:
            return interp.call_block(w_block, [args_w[0]])
        if len(args_w) == 2:
            return args_w[1]
        raise UnsupportedOperation('key not found: "%s" (KeyError)' % name)


class W_EnvKey(W_CFunc):
    def call(self, w_recv, args_w, w_block):
        return newbool(os.environ.get(_name(args_w[0])) is not None)


def install():
    for name, cls, arity in [('[]', W_EnvAref, 1), ('fetch', W_EnvFetch, -1),
                             ('key?', W_EnvKey, 1), ('include?', W_EnvKey, 1),
                             ('has_key?', W_EnvKey, 1)]:
        mid = symbols.intern(name)
        w_env_singleton.add_method(mid, cls(mid, arity))
    w_object_class.set_const(symbols.intern('ENV'), W_Env(w_object_class))
