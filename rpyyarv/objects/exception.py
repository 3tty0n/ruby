from rpyyarv import symbols
from rpyyarv.error import RubyRaise, UnsupportedOperation
from rpyyarv.methods import W_CFunc


class W_ExceptionNew(W_CFunc):
    def call(self, w_recv, args_w, w_block):
        raise UnsupportedOperation('%s.new is not supported yet'
                                   % w_recv.repr())


class W_Raise(W_CFunc):
    def call(self, w_recv, args_w, w_block):
        from rpyyarv.objects.klass import W_Class
        from rpyyarv.objects.string import W_String
        if len(args_w) == 0:
            raise UnsupportedOperation('raise without arguments (re-raising '
                                       '$!) is not supported yet')
        if len(args_w) > 2:
            raise UnsupportedOperation('raise with a backtrace is not '
                                       'supported yet')
        w_first = args_w[0]
        if isinstance(w_first, W_String) and len(args_w) == 1:
            raise RubyRaise('%s (RuntimeError)' % w_first.str_w())
        if not isinstance(w_first, W_Class):
            raise UnsupportedOperation('exception class/object expected')
        msg = w_first.name
        if len(args_w) == 2:
            w_msg = args_w[1]
            if not isinstance(w_msg, W_String):
                raise UnsupportedOperation('a raise message of %s is not '
                                           'supported yet' % w_msg.repr())
            msg = w_msg.str_w()
        raise RubyRaise('%s (%s)' % (msg, w_first.name))


def install_raise(w_class):
    for name in ['raise', 'fail']:
        mid = symbols.intern(name)
        w_class.add_method(mid, W_Raise(mid, -1, True))


def install(w_class):
    mid = symbols.intern('new')
    w_class.singleton_class().add_method(mid, W_ExceptionNew(mid, -1))
