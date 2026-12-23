from rpython.rtyper.tool import rffi_platform
from rpython.translator.tool.cbuild import ExternalCompilationInfo

from rpyyarv import host


_value = rffi_platform.ConstantInteger


def _word(struct, field):
    return _value('offsetof(%s, %s) / SIZEOF_VALUE' % (struct, field))


class CConfig(object):
    _compilation_info_ = ExternalCompilationInfo(
        includes=['ruby.h', 'internal.h', 'shape.h', 'internal/array.h',
                  'internal/class.h', 'internal/hash.h', 'internal/imemo.h',
                  'internal/numeric.h', 'internal/struct.h', 'iseq.h',
                  'vm_core.h', 'vm_callinfo.h', 'host/compat.h'],
        include_dirs=host.INCLUDE_DIRS)

    Q_FALSE = _value('RUBY_Qfalse')
    Q_NIL = _value('RUBY_Qnil')
    Q_TRUE = _value('RUBY_Qtrue')
    Q_UNDEF = _value('RUBY_Qundef')
    FIXNUM_FLAG = _value('RUBY_FIXNUM_FLAG')
    IMMEDIATE_MASK = _value('RUBY_IMMEDIATE_MASK')
    USE_FLONUM = _value('USE_FLONUM')
    FLONUM_MASK = _value('RUBY_FLONUM_MASK')
    FLONUM_FLAG = _value('RUBY_FLONUM_FLAG')
    SYMBOL_MASK = _value('~(~0UL << RUBY_SPECIAL_SHIFT)')
    SYMBOL_FLAG = _value('RUBY_SYMBOL_FLAG')

    FLAGS_WORD = _word('struct RBasic', 'flags')
    KLASS_WORD = _word('struct RBasic', 'klass')
    T_MASK = _value('RUBY_T_MASK')
    T_OBJECT = _value('RUBY_T_OBJECT')
    T_CLASS = _value('RUBY_T_CLASS')
    T_MODULE = _value('RUBY_T_MODULE')
    T_STRING = _value('RUBY_T_STRING')
    T_ARRAY = _value('RUBY_T_ARRAY')
    T_STRUCT = _value('RUBY_T_STRUCT')
    T_DATA = _value('RUBY_T_DATA')
    T_HASH = _value('RUBY_T_HASH')
    T_SYMBOL = _value('RUBY_T_SYMBOL')
    FL_FREEZE = _value('RUBY_FL_FREEZE')
    FL_SINGLETON = _value('RUBY_FL_SINGLETON')
    FL_SHAREABLE = _value('RUBY_FL_SHAREABLE')
    FL_TYPED_DATA = _value('RPYYARV_FL_TYPED_DATA')

    FLOAT_VALUE_WORD = _word('struct RFloat', 'float_value')

    SHAPE_SHIFT = _value('SHAPE_FLAG_SHIFT')
    SHAPE_ID_BITS = _value('SHAPE_ID_NUM_BITS')
    SHAPE_ID_FIELD = _value('RBASIC_SHAPE_ID_FIELD')
    IV_HEAP_MASK = _value('RPYYARV_IV_HEAP_MASK')
    IV_HEAP_BITS = _value('RPYYARV_IV_HEAP_BITS')
    IV_HEAP_BASE = _value('RPYYARV_IV_HEAP_BASE')
    IV_HEAP_IS_OBJECT = _value('RPYYARV_IV_HEAP_IS_OBJECT')
    SHAPE_OBJECT_MASK = _value('RPYYARV_SHAPE_OBJECT_MASK')
    SHAPE_FROZEN = _value('RPYYARV_SHAPE_FROZEN')
    SLOT_IN_HEAP = _value('RPYYARV_SLOT_IN_HEAP')
    FIELDS_WORD = _word('struct RObject', 'as.ary')
    DATA_FIELDS_WORD = _word('struct RTypedData', 'fields_obj')
    CLASS_FIELDS_WORD = _word('struct RClass_and_rb_classext_t',
                              'classext.fields_obj')
    RCLASS_BOXABLE = _value('RCLASS_BOXABLE')

    ARY_EMBED_FLAG = _value('RARRAY_EMBED_FLAG')
    ARY_EMBED_LEN_SHIFT = _value('RARRAY_EMBED_LEN_SHIFT')
    ARY_EMBED_LEN_MASK = _value('RARRAY_EMBED_LEN_MASK')
    ARY_HEAP_LEN_WORD = _word('struct RArray', 'as.heap.len')
    ARY_HEAP_CAPA_WORD = _word('struct RArray', 'as.heap.aux.capa')
    ARY_HEAP_PTR_WORD = _word('struct RArray', 'as.heap.ptr')
    ARY_EMBED_WORD = _word('struct RArray', 'as.ary')
    ARY_SHARED_FLAG = _value('RARRAY_SHARED_FLAG')
    ARY_SHARED_ROOT_FLAG = _value('RARRAY_SHARED_ROOT_FLAG')

    STR_NOEMBED = _value('RSTRING_NOEMBED')
    STR_LEN_WORD = _word('struct RString', 'len')
    STR_HEAP_PTR_WORD = _word('struct RString', 'as.heap.ptr')
    STR_EMBED_BYTE = _value('offsetof(struct RString, as.embed.ary)')

    HASH_PASS_AS_KEYWORDS = _value('RHASH_PASS_AS_KEYWORDS')
    HASH_ST_TABLE = _value('RHASH_ST_TABLE_FLAG')
    HASH_PROC_DEFAULT = _value('RHASH_PROC_DEFAULT')
    HASH_IFNONE_WORD = _word('struct RHash', 'ifnone')

    STRUCT_EMBED_LEN_SHIFT = _value('RSTRUCT_EMBED_LEN_SHIFT')
    STRUCT_EMBED_LEN_MASK = _value('RSTRUCT_EMBED_LEN_MASK')
    STRUCT_HEAP_LEN_WORD = _word('struct RStruct', 'as.heap.len')
    STRUCT_HEAP_PTR_WORD = _word('struct RStruct', 'as.heap.ptr')
    STRUCT_EMBED_WORD = _word('struct RStruct', 'as.ary')

    ENV_DATA_SIZE = _value('VM_ENV_DATA_SIZE')
    KW_SPECIFIED_BITS_MAX = _value('VM_KW_SPECIFIED_BITS_MAX')
    TAG_MASK = _value('RUBY_TAG_MASK')
    TAG_NONE = _value('RUBY_TAG_NONE')
    TAG_RETURN = _value('RUBY_TAG_RETURN')
    TAG_BREAK = _value('RUBY_TAG_BREAK')
    TAG_NEXT = _value('RUBY_TAG_NEXT')
    TAG_RETRY = _value('RUBY_TAG_RETRY')
    TAG_REDO = _value('RUBY_TAG_REDO')
    TAG_RAISE = _value('RUBY_TAG_RAISE')
    THROW_NO_ESCAPE = _value('VM_THROW_NO_ESCAPE_FLAG')
    DEFINECLASS_TYPE_MASK = _value('VM_DEFINECLASS_TYPE_MASK')
    DEFINECLASS_TYPE_CLASS = _value('VM_DEFINECLASS_TYPE_CLASS')
    DEFINECLASS_TYPE_SINGLETON_CLASS = _value(
        'VM_DEFINECLASS_TYPE_SINGLETON_CLASS')
    DEFINECLASS_TYPE_MODULE = _value('VM_DEFINECLASS_TYPE_MODULE')
    DEFINECLASS_FLAG_SCOPED = _value('VM_DEFINECLASS_FLAG_SCOPED')
    SPECIAL_OBJECT_VMCORE = _value('VM_SPECIAL_OBJECT_VMCORE')
    SPECIAL_OBJECT_CBASE = _value('VM_SPECIAL_OBJECT_CBASE')
    SPECIAL_OBJECT_CONST_BASE = _value('VM_SPECIAL_OBJECT_CONST_BASE')
    CHECKMATCH_TYPE_MASK = _value('VM_CHECKMATCH_TYPE_MASK')
    CHECKMATCH_TYPE_WHEN = _value('VM_CHECKMATCH_TYPE_WHEN')
    CHECKMATCH_TYPE_CASE = _value('VM_CHECKMATCH_TYPE_CASE')
    CHECKMATCH_TYPE_RESCUE = _value('VM_CHECKMATCH_TYPE_RESCUE')
    CHECKMATCH_ARRAY = _value('VM_CHECKMATCH_ARRAY')
    NEWARRAY_SEND_MAX = _value('VM_OPT_NEWARRAY_SEND_MAX')
    NEWARRAY_SEND_MIN = _value('VM_OPT_NEWARRAY_SEND_MIN')
    NEWARRAY_SEND_HASH = _value('VM_OPT_NEWARRAY_SEND_HASH')
    NEWARRAY_SEND_PACK = _value('VM_OPT_NEWARRAY_SEND_PACK')
    NEWARRAY_SEND_PACK_BUFFER = _value('VM_OPT_NEWARRAY_SEND_PACK_BUFFER')
    NEWARRAY_SEND_INCLUDE_P = _value('VM_OPT_NEWARRAY_SEND_INCLUDE_P')

    CALL_FLAG_ARGS_SPLAT = _value('VM_CALL_ARGS_SPLAT')
    CALL_FLAG_ARGS_BLOCKARG = _value('VM_CALL_ARGS_BLOCKARG')
    CALL_FLAG_FCALL = _value('VM_CALL_FCALL')
    CALL_FLAG_VCALL = _value('VM_CALL_VCALL')
    CALL_FLAG_ARGS_SIMPLE = _value('VM_CALL_ARGS_SIMPLE')
    CALL_FLAG_KWARG = _value('VM_CALL_KWARG')
    CALL_FLAG_KW_SPLAT = _value('VM_CALL_KW_SPLAT')
    CALL_FLAG_TAILCALL = _value('VM_CALL_TAILCALL')
    CALL_FLAG_SUPER = _value('VM_CALL_SUPER')
    CALL_FLAG_ZSUPER = _value('VM_CALL_ZSUPER')
    CALL_FLAG_OPT_SEND = _value('VM_CALL_OPT_SEND')
    CALL_FLAG_KW_SPLAT_MUT = _value('VM_CALL_KW_SPLAT_MUT')
    CALL_FLAG_ARGS_SPLAT_MUT = _value('VM_CALL_ARGS_SPLAT_MUT')
    CALL_FLAG_FORWARDING = _value('VM_CALL_FORWARDING')

    DEFINED_IVAR = _value('DEFINED_IVAR')
    DEFINED_GVAR = _value('DEFINED_GVAR')
    DEFINED_CVAR = _value('DEFINED_CVAR')
    DEFINED_CONST = _value('DEFINED_CONST')
    DEFINED_METHOD = _value('DEFINED_METHOD')
    DEFINED_YIELD = _value('DEFINED_YIELD')
    DEFINED_FUNC = _value('DEFINED_FUNC')
    DEFINED_CONST_FROM = _value('DEFINED_CONST_FROM')


globals().update(rffi_platform.configure(CConfig))
