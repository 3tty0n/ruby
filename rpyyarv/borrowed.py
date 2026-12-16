from __future__ import absolute_import


def make_borrowed_entry(read_word, read_list, plain_arity, open_frame,
                        bind_word, run, enter_list):
    def enter(target, argv, argc, flag, ctx):
        arity = plain_arity(target, argc, flag)
        if arity < 0:
            return enter_list(target, read_list(argv, argc), flag, ctx)
        frame = open_frame(target, ctx)
        n = argc if argc < arity else arity
        i = 0
        while i < n:
            bind_word(frame, i, read_word(argv, i))
            i += 1
        return run(target, frame)
    return enter
