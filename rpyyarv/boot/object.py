from __future__ import absolute_import


from rpyyarv.boot._core import VALUE
from rpyyarv.boot._shim import shim
from rpyyarv import value as _value


_c_is_array = shim('is_array', 'VALUE v', 'bool', 'RB_TYPE_P(v, T_ARRAY)',
                reenters=False, gc=False)

_c_is_symbol = shim('is_symbol', 'VALUE v', 'bool', 'SYMBOL_P(v)',
                 reenters=False, gc=False)

is_fixnum = shim('is_fixnum', 'VALUE v', 'bool', 'FIXNUM_P(v)',
                 reenters=False, gc=False)

_c_is_string = shim('is_string', 'VALUE v', 'bool', 'RB_TYPE_P(v, T_STRING)',
                 reenters=False, gc=False)

_c_is_hash = shim('is_hash', 'VALUE v', 'bool', 'RB_TYPE_P(v, T_HASH)',
               reenters=False, gc=False)

is_nil = shim('is_nil', 'VALUE v', 'bool', 'NIL_P(v)',
              reenters=False, gc=False)

is_true = shim('is_true', 'VALUE v', 'bool', 'v == Qtrue',
               reenters=False, gc=False)

is_false = shim('is_false', 'VALUE v', 'bool', 'v == Qfalse',
                reenters=False, gc=False)

from rpyyarv.value import is_array, is_symbol, is_string, is_hash
from rpyyarv.value import is_class_or_module as is_class

_CORE_CLASSES = [
    (_value.C_OBJECT, 'rb_cObject'),
    (_value.C_INTEGER, 'rb_cInteger'),
    (_value.C_FLOAT, 'rb_cFloat'),
    (_value.C_SYMBOL, 'rb_cSymbol'),
    (_value.C_NILCLASS, 'rb_cNilClass'),
    (_value.C_TRUECLASS, 'rb_cTrueClass'),
    (_value.C_FALSECLASS, 'rb_cFalseClass'),
    (_value.C_STRING, 'rb_cString'),
    (_value.C_ARRAY, 'rb_cArray'),
    (_value.C_HASH, 'rb_cHash'),
    (_value.C_CLASS, 'rb_cClass'),
    (_value.C_MODULE, 'rb_cModule'),
    (_value.C_BASIC_OBJECT, 'rb_cBasicObject'),
    (_value.C_MATH, 'rb_mMath'),
    (_value.C_STRUCT, 'rb_cStruct'),
]
core_class = shim(
    'core_class', 'int which', 'VALUE',
    'switch (which) {%s default: return 0; }'
    % ''.join(' case %d: return %s;' % row for row in _CORE_CLASSES),
    reenters=False, gc=False)

num2long = shim('num2long', 'VALUE v', 'long',
                'FIXNUM_P(v) ? FIX2LONG(v) : 0', reenters=False, gc=False)

alloc_entry = shim('alloc_entry', 'VALUE klass', 'VALUE',
                   '(VALUE)rb_rpyyarv_alloc_entry(klass)',
                   reenters=False, gc=False)

obj_alloc_checked = shim('obj_alloc_checked', 'VALUE klass', 'VALUE',
                         'rb_rpyyarv_obj_alloc(klass)',
                         reenters=False)

alloc_with = shim('alloc_with', 'VALUE klass, VALUE func', 'VALUE',
                  'rb_rpyyarv_alloc_with(klass, (const void *)func)',
                  reenters=False)

struct_set = shim('struct_set', 'VALUE obj, int index, VALUE v', 'void',
                  'RSTRUCT_SET(obj, index, v)', reenters=False, gc=False)

struct_alloc = shim('struct_alloc', 'VALUE klass', 'VALUE', '''
    if (SPECIAL_CONST_P(klass) || !RB_TYPE_P(klass, T_CLASS)
        || RCLASS_SINGLETON_P(klass) || !RCLASS_INITIALIZED_P(klass))
        return Qundef;
    return rb_obj_alloc(klass);''', raises=False)

inspect = shim('inspect_cstr', 'VALUE obj', 'str', """
    VALUE text = rb_inspect(obj);
    return rb_string_value_cstr(&text);""", otherwise='"<inspect failed>"')

shape_iv_index = shim('shape_iv_index', 'uint shape_id, ID rid', 'int',
                      'shape_iv_index(shape_id, rid)',
                      reenters=False, gc=False)

shape_add_ivar_slot = shim(
    'shape_add_ivar_slot', 'uint before, uint after, ID rid', 'int',
    'shape_add_ivar_slot(before, after, rid)', reenters=False, gc=False)

obj_is_kind_of = shim('obj_is_kind_of', 'VALUE obj, VALUE klass', 'bool',
                      'RTEST(rb_obj_is_kind_of(obj, klass))',
                      protect='kind_of?')

RANGE_BEG, RANGE_END, RANGE_EXCL = 0, 1, 2
range_part = shim('range_part', 'VALUE r, int which', 'VALUE', """
    if (SPECIAL_CONST_P(r) || !RB_TYPE_P(r, T_STRUCT)) return Qundef;
    if (rb_obj_class(r) != rb_cRange) return Qundef;
    return which == %d ? RANGE_BEG(r)
         : which == %d ? RANGE_END(r) : RANGE_EXCL(r);"""
                  % (RANGE_BEG, RANGE_END), reenters=False, gc=False)

struct_arity = shim('struct_arity', 'VALUE klass', 'long', """
    VALUE members = rb_struct_s_members(klass), m;
    if (RTEST(rb_funcall(klass, rb_intern("keyword_init?"), 0))) return -1;
    if (!RB_TYPE_P(members, T_ARRAY)) return -1;
    m = rb_funcall(klass, rb_intern("method"), 1, ID2SYM(rb_intern("new")));
    if (!NIL_P(rb_funcall(m, rb_intern("source_location"), 0))) return -1;
    return RARRAY_LEN(members);""", otherwise='-1', before="""
    if (SPECIAL_CONST_P(klass) || !RB_TYPE_P(klass, T_CLASS)
        || RCLASS_SINGLETON_P(klass) || !RCLASS_INITIALIZED_P(klass)
        || rb_get_alloc_func(klass) == 0)
        return -1;""")
