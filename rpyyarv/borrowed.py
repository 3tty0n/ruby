"""Entering a callee with words the caller lends in its own buffer.

Independent of the guest language. A host that calls back into the
interpreter often passes the arguments as a vector it owns, kept alive
and rooted until the callback returns. When the callee takes those words
one to one, it can bind them from that vector. No list is built, and the
host does not have to own a copy. Any other shape copies the vector once
and takes the general entry.

The factory runs at translation time. See host_entry.org.
"""
from __future__ import absolute_import


def make_borrowed_entry(read_word, read_list, plain_arity, open_frame,
                        bind_word, run, enter_list):
    """Bind the lender's ABI and the guest's binding policy.

    read_word(argv, i)            -> word i of the lent vector
    read_list(argv, argc)         -> a list copy, for the general entry
    plain_arity(target, argc, flag)
                                  -> how many parameters take words one to
                                     one, or -1 when the words need reshaping
    open_frame(target, ctx)       -> a fresh frame, parameters at defaults
    bind_word(frame, i, word)
    run(target, frame)            -> the result
    enter_list(target, words, flag, ctx)
                                  -> the general entry

    Contract:
    - The lender keeps argv and the words in it alive and rooted from the
      call until enter returns. Nothing keeps argv after binding: run sees
      only the frame.
    - plain_arity does no guest-visible work. -1 means only that the
      general entry runs. On a plain shape, binding min(argc, arity) words
      leaves the frame as enter_list would for those words. The general
      entry drops extra words and leaves missing ones at their defaults.
    - open_frame and bind_word do no guest-visible work, so the two paths
      run the same guest code in the same order.
    """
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
