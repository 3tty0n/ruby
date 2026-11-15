from rpyyarv import symbols
from rpyyarv.error import UnsupportedOperation
from rpyyarv.methods import W_CFunc


class W_ExceptionNew(W_CFunc):
    def call(self, w_recv, args_w, w_block):
        raise UnsupportedOperation('%s.new is not supported yet'
                                   % w_recv.repr())


def install(w_class):
    mid = symbols.intern('new')
    w_class.singleton_class().add_method(mid, W_ExceptionNew(mid, -1))
