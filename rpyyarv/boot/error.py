from __future__ import absolute_import


from rpyyarv.boot._core import VALUE
from rpyyarv.boot._shim import shim


swap_errinfo = shim('rb_rpyyarv_swap_errinfo', 'VALUE v', 'VALUE',
                    raises=False)

cleanup_with_error = shim('cleanup_with_error', 'VALUE v', 'int', '''
    rb_set_errinfo(v);
    return ruby_cleanup(6);''', raises=False)

refuse_rescue_pattern = shim('refuse_rescue_pattern', '', 'void', '''
    rb_raise(rb_eTypeError, "class or module required for rescue clause");''',
    protect='rescue')

refuse_super = shim('refuse_super', '', 'VALUE', '''
    rb_raise(rb_eNoMethodError, "super called outside of method");''',
    protect='super')

stack_error = shim('stack_error', '', 'VALUE', '''
    return rb_exc_new_cstr(rb_eSysStackError, "stack level too deep");''',
                   protect='SystemStackError')

frame_line = shim('frame_line', 'str path, long line, str label, '
                  'VALUE owner, str method', 'VALUE', '''
    rb_encoding *utf8 = rb_utf8_encoding();
    int head = (int)strlen(label) - (int)strlen(method);
    int single = owner && RCLASS_SINGLETON_P(owner);
    VALUE shown = single ? rb_class_attached_object(owner) : owner;
    VALUE name = shown && (RB_TYPE_P(shown, T_CLASS) || RB_TYPE_P(shown, T_MODULE))
        ? rb_mod_name(shown) : Qnil;
    if (NIL_P(name) || head < 0 || strcmp(label + head, method))
        return rb_enc_sprintf(utf8, "%s:%ld:in '%s'", path, line, label);
    return rb_enc_sprintf(utf8, "%s:%ld:in '%.*s%"PRIsVALUE"%c%s'", path, line,
                          head, label, name, single ? '.' : '#', method);''',
                  protect='backtrace')

set_backtrace = shim('set_backtrace', 'VALUE exc, VALUE lines', 'void', '''
    rb_funcall(exc, rb_intern("set_backtrace"), 1, lines);''',
                     protect='set_backtrace')

arity_error = shim('arity_error', 'int given, int min, int max', 'VALUE', """
    VALUE mesg = rb_sprintf("wrong number of arguments (given %d, expected %d",
                            given, min);
    if (max < 0) rb_str_cat_cstr(mesg, "+");
    else if (min != max) rb_str_catf(mesg, "..%d", max);
    return rb_exc_new_str(rb_eArgError, rb_str_cat_cstr(mesg, ")"));""",
                   protect='ArgumentError')

keyword_error = shim('keyword_error', 'str kind, VALUE keys', 'VALUE', """
    long len = RARRAY_LEN(keys);
    VALUE mesg = rb_sprintf("%s keyword%.*s", kind, len > 1, "s");
    for (long i = 0; i < len; i++) {
        rb_str_cat_cstr(mesg, i ? ", " : ": ");
        rb_str_append(mesg, rb_inspect(RARRAY_AREF(keys, i)));
    }
    return rb_exc_new_str(rb_eArgError, mesg);""", protect='ArgumentError')

local_jump_error = shim('local_jump_error', 'str mesg, VALUE val, int reason',
                        'VALUE', """
    static const char *const reasons[] = {
        "noreason", "return", "break", "next", "retry", "redo"};
    VALUE exc = rb_exc_new2(rb_eLocalJumpError, mesg);
    rb_iv_set(exc, "@exit_value", val);
    rb_iv_set(exc, "@reason", ID2SYM(rb_intern(reasons[reason])));
    return exc;""", protect='LocalJumpError')
