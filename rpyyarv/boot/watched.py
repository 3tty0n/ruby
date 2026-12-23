from __future__ import absolute_import

from rpyyarv.boot._shim import shim

watched = []


def _watch(klass, name, visibility=0):
    watched.append((klass, name, visibility))
    return len(watched) - 1


def _unchanged(klass, name, visibility):
    method = '%s, rb_intern("%s")' % (klass, name)
    return ('(rb_method_basic_definition_p(%s) && '
            'rb_rpyyarv_method_visibility(%s) == %d && '
            '!rb_rpyyarv_refined_p(%s))' % (method, method, visibility, method))


B_INT_PLUS = _watch('rb_cInteger', '+')
B_INT_MINUS = _watch('rb_cInteger', '-')
B_INT_MULT = _watch('rb_cInteger', '*')
B_INT_DIV = _watch('rb_cInteger', '/')
B_INT_MOD = _watch('rb_cInteger', '%')
B_INT_EQ = _watch('rb_cInteger', '==')
B_INT_LT = _watch('rb_cInteger', '<')
B_INT_LE = _watch('rb_cInteger', '<=')
B_INT_GT = _watch('rb_cInteger', '>')
B_INT_GE = _watch('rb_cInteger', '>=')
B_INT_AND = _watch('rb_cInteger', '&')
B_INT_OR = _watch('rb_cInteger', '|')
B_INT_XOR = _watch('rb_cInteger', '^')
B_INT_RSHIFT = _watch('rb_cInteger', '>>')
B_ARY_AREF = _watch('rb_cArray', '[]')
B_ARY_ASET = _watch('rb_cArray', '[]=')
B_ARY_LENGTH = _watch('rb_cArray', 'length')
B_ARY_SIZE = _watch('rb_cArray', 'size')
B_ARY_EMPTY_P = _watch('rb_cArray', 'empty?')
B_SYM_EQ = _watch('rb_cSymbol', '==')
B_RNG_BEGIN = _watch('rb_cRange', 'begin')
B_RNG_END = _watch('rb_cRange', 'end')
B_RNG_EXCL = _watch('rb_cRange', 'exclude_end?')
B_FLT_PLUS = _watch('rb_cFloat', '+')
B_FLT_MINUS = _watch('rb_cFloat', '-')
B_FLT_MULT = _watch('rb_cFloat', '*')
B_FLT_DIV = _watch('rb_cFloat', '/')
B_FLT_LT = _watch('rb_cFloat', '<')
B_FLT_LE = _watch('rb_cFloat', '<=')
B_FLT_GT = _watch('rb_cFloat', '>')
B_FLT_GE = _watch('rb_cFloat', '>=')
B_FLT_EQ = _watch('rb_cFloat', '==')
B_MATH_SQRT = _watch('CLASS_OF(rb_mMath)', 'sqrt')
B_ARY_NEW = _watch('CLASS_OF(rb_cArray)', 'new')
B_ARY_INITIALIZE = _watch('rb_cArray', 'initialize', visibility=1)
B_NIL_NIL_P = _watch('rb_cNilClass', 'nil?')
B_STR_FREEZE = _watch('rb_cString', 'freeze')
B_STR_EQ = _watch('rb_cString', '==')
B_KERNEL_SEND = _watch('rb_mKernel', 'send')
B_BASIC_SEND = _watch('rb_cBasicObject', '__send__')
B_ARY_LTLT = _watch('rb_cArray', '<<')
B_FLT_POW = _watch('rb_cFloat', '**')
B_INT_POW = _watch('rb_cInteger', '**')
B_MATH_COS = _watch('CLASS_OF(rb_mMath)', 'cos')
B_INT_TO_F = _watch('rb_cInteger', 'to_f')
B_FLT_TO_F = _watch('rb_cFloat', 'to_f')
B_SYM_NAME = _watch('rb_cSymbol', 'name')
B_STR_LTLT = _watch('rb_cString', '<<')
B_KERNEL_NIL_P = _watch('rb_mKernel', 'nil?')
B_BASIC_INSTANCE_EVAL = _watch('rb_cBasicObject', 'instance_eval')
B_BASIC_INSTANCE_EXEC = _watch('rb_cBasicObject', 'instance_exec')
B_HASH_AREF = _watch('rb_cHash', '[]')
B_STR_TO_S = _watch('rb_cString', 'to_s')
B_KERNEL_EQQ = _watch('rb_mKernel', '===')
B_KERNEL_KIND_OF = _watch('rb_mKernel', 'kind_of?')
B_KERNEL_IS_A = _watch('rb_mKernel', 'is_a?')
B_HASH_ASET = _watch('rb_cHash', '[]=')
B_STR_EQQ = _watch('rb_cString', '===')
B_STR_START_WITH = _watch('rb_cString', 'start_with?')
B_KERNEL_PUBLIC_SEND = _watch('rb_mKernel', 'public_send')
B_ARY_MAX = _watch('rb_cArray', 'max')
B_ARY_MIN = _watch('rb_cArray', 'min')
B_INT_CMP = _watch('rb_cInteger', '<=>')
B_FLT_CMP = _watch('rb_cFloat', '<=>')

assert len(watched) <= 64

changed_mask = shim('changed_mask', '', 'VALUE', 'VALUE mask = 0;\n' + ''.join(
    '    mask |= (VALUE)!%s << %d;\n' % (_unchanged(*row), bit)
    for bit, row in enumerate(watched)) + '    return mask;', raises=False)

_projections = []


def _project(klass, names):
    start = len(_projections)
    for name in names:
        _projections.append('%s << %d' % (_unchanged(klass, name, 0),
                                          len(_projections)))
    return start


_MEASURES = ['length', 'size', 'empty?']
STRING_MEASURE = _project('rb_cString', _MEASURES)
HASH_MEASURE = _project('rb_cHash', _MEASURES)
ARRAY_FIRST = _project('rb_cArray', ['first'])
ARRAY_LAST = _project('rb_cArray', ['last'])
projection_mask = shim('projection_mask', '', 'int', ' | '.join(_projections),
                       raises=False)
