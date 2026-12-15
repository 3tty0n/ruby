# Hot iterators as Ruby, so their back edge is one the JIT can trace rather than a CRuby rb_block_call it cannot see into.
# Each keeps CRuby's no-block arm: without it `[1,2].each` yields instead of answering an Enumerator.

class Integer
  def times
    return to_enum(:times) unless block_given?
    i = 0
    while i < self
      yield i
      i = i + 1
    end
    self
  end

  def upto(n)
    return to_enum(:upto, n) unless block_given?
    i = self
    while i <= n
      yield i
      i = i + 1
    end
    self
  end

  # Two positional arguments only; every other form fails loudly in the caller.
  def step(limit, step)
    return to_enum(:step, limit, step) unless block_given?
    i = self
    if step > 0
      while i <= limit
        yield i
        i = i + step
      end
    else
      while i >= limit
        yield i
        i = i + step
      end
    end
    self
  end

  def downto(n)
    return to_enum(:downto, n) unless block_given?
    i = self
    while i >= n
      yield i
      i = i - 1
    end
    self
  end
end

class Array
  def each
    return to_enum(:each) unless block_given?
    i = 0
    while i < self.length
      yield self[i]
      i = i + 1
    end
    self
  end

  # Like rb_ary_reverse_each, shorten the remaining prefix after a shrink.
  def reverse_each
    return to_enum(:reverse_each) { __rpyyarv_array_length__ } unless block_given?
    i = __rpyyarv_array_length__
    while i > 0
      i -= 1
      yield __rpyyarv_array_entry__(i)
      n = __rpyyarv_array_length__
      i = n if n < i
    end
    self
  end

  # Keep the comparison block on trace. Numeric results search for an
  # exact match, boolean results search for the first satisfied index.
  def bsearch_index
    return to_enum(:bsearch_index) unless block_given?
    low = 0
    high = __rpyyarv_array_length__
    found = false
    while low < high
      mid = low + (high - low) / 2
      result = yield __rpyyarv_array_entry__(mid)
      if result
        if true.equal?(result)
          found = true
        else
          sign = __rpyyarv_bsearch_sign__(result)
          return mid if sign == 0
          if sign > 0
            low = mid + 1
            next
          end
        end
        high = mid
      else
        low = mid + 1
      end
    end
    found ? low : nil
  end

  def each_index
    return to_enum(:each_index) unless block_given?
    i = 0
    while i < self.length
      yield i
      i = i + 1
    end
    self
  end

  # Not an iterator: the funcallv it replaces kept so_matrix's innermost each
  # from tracing.
  def at(i)
    self[i]
  end

  def map
    return to_enum(:map) unless block_given?
    out = []
    i = 0
    while i < self.length
      out << yield(self[i])
      i = i + 1
    end
    out
  end

  def select
    return to_enum(:select) unless block_given?
    out = []
    i = 0
    while i < self.length
      v = self[i]
      out << v if yield v
      i = i + 1
    end
    out
  end
  alias_method :filter, :select

  # The block arm only; liquid's scope walk calls it per variable lookup.
  def find_index(*args)
    if args.length == 0
      return to_enum(:find_index) unless block_given?
      i = 0
      while i < self.length
        return i if yield self[i]
        i = i + 1
      end
      nil
    elsif args.length == 1
      obj = args[0]
      i = 0
      while i < self.length
        return i if self[i] == obj
        i = i + 1
      end
      nil
    else
      raise ArgumentError, "wrong number of arguments (given #{args.length}, expected 0..1)"
    end
  end
end

class Integer
  # `& 1` folds to one masked compare in a trace; the C even? was a full send.
  def even? = self & 1 == 0
  def odd? = self & 1 == 1
end

module Enumerable
  # Covers every enumerable whose #each is native (Hash, and rubykon's Board);
  # Array#inject also lands here, since CRuby defines inject on Enumerable only.
  def inject(*args)
    init_given = false
    init = nil
    sym = nil
    if args.length == 1
      if block_given?
        init = args[0]
        init_given = true
      else
        sym = args[0]
      end
    elsif args.length == 2
      init = args[0]
      init_given = true
      sym = args[1]
    end
    acc = init
    first = !init_given
    each do |*e|
      v = e.length == 1 ? e[0] : e
      if first
        acc = v
        first = false
      elsif sym
        acc = acc.__send__(sym, v)
      else
        acc = yield(acc, v)
      end
    end
    acc
  end
  alias_method :reduce, :inject

  def map
    return to_enum(:map) unless block_given?
    out = []
    each do |*e|
      out << (e.length == 1 ? yield(e[0]) : yield(e))
    end
    out
  end
  alias_method :collect, :map

  def find
    return to_enum(:find) unless block_given?
    each do |*e|
      v = e.length == 1 ? e[0] : e
      return v if yield(v)
    end
    nil
  end
  alias_method :detect, :find
end

class Array
  def empty? = length == 0

  def include?(obj)
    i = 0
    while i < self.length
      return true if self[i] == obj
      i = i + 1
    end
    false
  end

  def count(obj = (no_obj = true; nil))
    if no_obj
      return length unless block_given?
      n = 0
      i = 0
      while i < self.length
        n += 1 if yield self[i]
        i = i + 1
      end
      n
    else
      n = 0
      i = 0
      while i < self.length
        n += 1 if self[i] == obj
        i = i + 1
      end
      n
    end
  end

  def any?(pat = (no_pat = true; nil))
    unless no_pat
      i = 0
      while i < self.length
        return true if pat === self[i]
        i = i + 1
      end
      return false
    end
    i = 0
    if block_given?
      while i < self.length
        return true if yield self[i]
        i = i + 1
      end
    else
      while i < self.length
        return true if self[i]
        i = i + 1
      end
    end
    false
  end

  def all?(pat = (no_pat = true; nil))
    unless no_pat
      i = 0
      while i < self.length
        return false unless pat === self[i]
        i = i + 1
      end
      return true
    end
    i = 0
    if block_given?
      while i < self.length
        return false unless yield self[i]
        i = i + 1
      end
    else
      while i < self.length
        return false unless self[i]
        i = i + 1
      end
    end
    true
  end
end

class Hash
  # These walk a flat [k0, v0, ...] snapshot, one C call for the whole hash,
  # so mutation during iteration is not the error CRuby raises.
  def each
    return to_enum(:each) unless block_given?
    ps = __rpyyarv_hash_pairs__(self)
    i = 0
    # rb_block_pair_yield_optimizable: |k, v| takes the pair unpacked.
    if __rpyyarv_pair_yield__
      while i < ps.length
        yield ps[i], ps[i + 1]
        i = i + 2
      end
    else
      while i < ps.length
        yield [ps[i], ps[i + 1]]
        i = i + 2
      end
    end
    self
  end
  alias_method :each_pair, :each

  def each_key
    return to_enum(:each_key) unless block_given?
    ks = keys
    i = 0
    while i < ks.length
      yield ks[i]
      i = i + 1
    end
    self
  end

  def select
    return to_enum(:select) unless block_given?
    out = {}
    ps = __rpyyarv_hash_pairs__(self)
    i = 0
    while i < ps.length
      k = ps[i]
      v = ps[i + 1]
      out[k] = v if yield k, v
      i = i + 2
    end
    out
  end
  alias_method :filter, :select

  def merge!(*others)
    i = 0
    while i < others.length
      o = others[i]
      o = Hash.try_convert(o) unless o.is_a?(Hash)
      if o.nil?
        d = others[i]
        # rb_to_hash_type names nil/true/false themselves, others by class.
        n = d.nil? || d == true || d == false ? d.inspect : d.class.to_s
        raise TypeError, "no implicit conversion of #{n} into Hash"
      end
      ps = __rpyyarv_hash_pairs__(o)
      j = 0
      while j < ps.length
        k = ps[j]
        v = ps[j + 1]
        if block_given? && key?(k)
          self[k] = yield(k, self[k], v)
        else
          self[k] = v
        end
        j = j + 2
      end
      i = i + 1
    end
    self
  end
  alias_method :update, :merge!

  # fetch never consults the default; key? then [] only touches stored pairs.
  # An optional, not *args: a rest Array per call is what the C one avoids.
  def fetch(k, default = (no_default = true; nil))
    return self[k] if key?(k)
    return yield(k) if block_given?
    return default unless no_default
    raise KeyError.new("key not found: #{k.inspect}", receiver: self, key: k)
  end
end

class Range
  def each
    return to_enum(:each) unless block_given?
    i = self.begin
    hi = self.end
    # An Integer start steps by +1 whatever the end is: nil means endless and
    # a Float only bounds it. Materialising would hang on both (range.c).
    if i.is_a?(Integer)
      if hi.nil?
        while true
          yield i
          i = i + 1
        end
      end
      if self.exclude_end?
        while i < hi
          yield i
          i = i + 1
        end
      else
        while i <= hi
          yield i
          i = i + 1
        end
      end
      return self
    end
    # A String start needs succ, so CRuby's own to_a walks it.
    a = self.to_a
    j = 0
    while j < a.length
      yield a[j]
      j = j + 1
    end
    self
  end
end

# The block arm only, so a send without a block (an Enumerator, Array#sum's own
# fast path, a bad argument) stays CRuby's: the pragma has dispatch skip these
# entries then. Enumerable's also skip a receiver whose #each is CRuby's (Set,
# Struct, an Enumerator): those would only add a Ruby frame to the host block.
# They skip one whose #each is Hash#each above too: that walks a snapshot, and
# CRuby's own see the live table under its iteration lock. Hash's own block
# methods are not owned here for the same reason (owned_iteration.org).
# Where CRuby's method does not call #each (Array and Range's own), the loop
# walks the receiver directly through the host reads below.
class Array
  __rpyyarv_block_only__

  alias_method :__rpyyarv_c_sum, :sum
  alias_method :__rpyyarv_c_rindex, :rindex
  private :__rpyyarv_c_sum, :__rpyyarv_c_rindex
  # An alias of the prelude's own def (not private: CRuby has no such method).
  alias_method :__rpyyarv_bsearch_index, :bsearch_index

  # rb_ary_sum: exact Integer/Rational addition, Kahan-Babuska once a Float
  # appears, plain #+ for any other start value.
  def sum(init = 0)
    # A Float start makes CRuby yield the element that ended its exact phase a
    # second time (array.c, --i), so that arm stays CRuby's.
    return __rpyyarv_c_sum(init) { |e| yield e } if init.is_a?(Float)
    v = init
    i = 0
    unless v.is_a?(Integer) || v.is_a?(Rational)
      while i < __rpyyarv_array_length__
        v = v + yield(__rpyyarv_array_entry__(i))
        i = i + 1
      end
      return v
    end
    while i < __rpyyarv_array_length__
      e = yield __rpyyarv_array_entry__(i)
      i = i + 1
      if e.is_a?(Integer) || e.is_a?(Rational)
        v = v + e
      elsif e.is_a?(Float)
        # Operators only: -x, abs and nan? are sends that leave the trace.
        f = v.to_f
        c = 0.0
        inf = Float::INFINITY
        ninf = -inf
        while true
          if e.is_a?(Float)
            x = e
          elsif e.is_a?(Integer) || e.is_a?(Rational)
            x = e.to_f
          else
            v = f + e
            break
          end
          if f != f
          elsif x != x
            f = x
          elsif x == inf || x == ninf
            f = (f == inf || f == ninf) && (x < 0.0) != (f < 0.0) ? Float::NAN : x
          elsif f == inf || f == ninf
          else
            t = f + x
            if (f < 0.0 ? 0.0 - f : f) >= (x < 0.0 ? 0.0 - x : x)
              c += ((f - t) + x)
            else
              c += ((x - t) + f)
            end
            f = t
          end
          return f + c if i >= __rpyyarv_array_length__
          e = yield __rpyyarv_array_entry__(i)
          i = i + 1
        end
        break
      else
        v = v + e
        break
      end
    end
    while i < __rpyyarv_array_length__
      v = v + yield(__rpyyarv_array_entry__(i))
      i = i + 1
    end
    v
  end

  def find(if_none = nil)
    i = 0
    while i < __rpyyarv_array_length__
      v = __rpyyarv_array_entry__(i)
      return v if yield v
      i = i + 1
    end
    return if_none.call unless if_none.nil?
    nil
  end
  alias_method :detect, :find

  def reject
    out = []
    i = 0
    while i < __rpyyarv_array_length__
      v = __rpyyarv_array_entry__(i)
      out << v unless yield v
      i = i + 1
    end
    out
  end

  # With an argument CRuby ignores the block (and warns), so that stays CRuby's.
  def rindex(obj = (no_obj = true; nil))
    return __rpyyarv_c_rindex(obj) { |x| yield x } unless no_obj
    i = __rpyyarv_array_length__
    while i > 0
      i = i - 1
      return i if yield __rpyyarv_array_entry__(i)
      i = __rpyyarv_array_length__ if i > __rpyyarv_array_length__
    end
    nil
  end

  # CRuby's select_bang_ensure: a break or raise keeps what the loop had
  # filtered so far and leaves the unvisited tail in place.
  def delete_if
    raise FrozenError.new("can't modify frozen #{self.class}: #{inspect}", receiver: self) if frozen?
    i1 = 0
    i2 = 0
    begin
      while i1 < __rpyyarv_array_length__
        v = __rpyyarv_array_entry__(i1)
        unless yield v
          self[i2] = v if i1 != i2
          i2 = i2 + 1
        end
        i1 = i1 + 1
      end
    ensure
      self[i2, i1 - i2] = [] if i2 < __rpyyarv_array_length__ && i2 < i1
    end
    self
  end

  def select!
    raise FrozenError.new("can't modify frozen #{self.class}: #{inspect}", receiver: self) if frozen?
    i1 = 0
    i2 = 0
    changed = false
    begin
      while i1 < __rpyyarv_array_length__
        v = __rpyyarv_array_entry__(i1)
        if yield v
          self[i2] = v if i1 != i2
          i2 = i2 + 1
        end
        i1 = i1 + 1
      end
      changed = i1 != i2
    ensure
      self[i2, i1 - i2] = [] if i2 < __rpyyarv_array_length__ && i2 < i1
    end
    changed ? self : nil
  end
  alias_method :filter!, :select!

  def map!
    raise FrozenError.new("can't modify frozen #{self.class}: #{inspect}", receiver: self) if frozen?
    i = 0
    while i < __rpyyarv_array_length__
      self[i] = yield __rpyyarv_array_entry__(i)
      i = i + 1
    end
    self
  end
  alias_method :collect!, :map!

  # bsearch_index is the walk above (defined where the Array loops are); only
  # the element it answers is added here.
  def bsearch
    i = __rpyyarv_bsearch_index { |x| yield x }
    i && __rpyyarv_array_entry__(i)
  end
end

module Enumerable
  __rpyyarv_block_each_only__

  alias_method :__rpyyarv_c_all?, :all?
  alias_method :__rpyyarv_c_each_cons, :each_cons
  alias_method :__rpyyarv_c_max_by, :max_by
  private :__rpyyarv_c_all?, :__rpyyarv_c_each_cons, :__rpyyarv_c_max_by

  # With a pattern CRuby ignores the block, so that stays CRuby's.
  def all?(pat = (no_pat = true; nil))
    return __rpyyarv_c_all?(pat) { |*e| yield(*e) } unless no_pat
    each do |*e|
      return false unless (e.length == 1 ? yield(e[0]) : yield(*e))
    end
    true
  end

  # A window the block can keep is a fresh Array; CRuby's recycled one (for a
  # block of two or more parameters) is invisible to it.
  def each_cons(n)
    # A size CRuby rejects or converts (nil, 2.5, a String) raises there.
    return __rpyyarv_c_each_cons(n) { |a| yield a } unless n.is_a?(Integer) && n > 0 && n <= 4611686018427387903
    # enum_size_over_p: a receiver that knows it is too small is not walked.
    s = respond_to?(:size) ? size : nil
    return self if s.is_a?(Integer) && n > s
    buf = []
    k = 0
    each do |*e|
      buf << (e.length == 1 ? e[0] : (e.length == 0 ? nil : e))
      if buf.length - k > n
        k = k + 1
      end
      if buf.length - k == n
        yield buf[k, n]
        if k >= 64
          buf = buf[k, n]
          k = 0
        end
      end
    end
    self
  end

  def max_by(n = nil)
    return __rpyyarv_c_max_by(n) { |*a| yield(*a) } unless n.nil?
    first = true
    best = nil
    best_v = nil
    each do |*e|
      x = e.length == 1 ? e[0] : (e.length == 0 ? nil : e)
      v = e.length == 1 ? yield(e[0]) : (e.length == 0 ? yield : yield(e))
      if first
        first = false
        best_v = v
        best = x
      else
        c = v <=> best_v
        if c.nil?
          # A variable, not a literal: opt_newarray_send words this error in
          # the other order than the Array#max call CRuby's max_by shares.
          pair = [v, best_v]
          pair.max
          raise ArgumentError, "comparison of #{v.class} with #{best_v.inspect} failed"
        end
        if c > 0
          best_v = v
          best = x
        end
      end
    end
    best
  end
end

class Range
  __rpyyarv_block_only__

  alias_method :__rpyyarv_c_bsearch, :bsearch
  private :__rpyyarv_c_bsearch

  # BSEARCH_FIXNUM only. Float, endless and Bignum ranges stay CRuby's, which
  # probes them differently.
  def bsearch
    low = self.begin
    high = self.end
    # Fixnum bounds, written as Fixnums: a Bignum literal would compare in C.
    unless low.is_a?(Integer) && high.is_a?(Integer) &&
           low >= -4611686018427387904 && low <= 4611686018427387903 &&
           high >= -4611686018427387904 && high <= 4611686018427387903
      return __rpyyarv_c_bsearch { |x| yield x }
    end
    high = high + 1 unless self.exclude_end?
    low = low - 1
    satisfied = nil
    while low + 1 < high
      if (high < 0) == (low < 0)
        mid = low + (high - low) / 2
      else
        s = low + high
        mid = s < 0 ? 0 - (0 - s) / 2 : s / 2
      end
      v = yield mid
      if v
        if true.equal?(v)
          satisfied = mid
        else
          sign = __rpyyarv_bsearch_sign__(v)
          return mid if sign == 0
          if sign > 0
            low = mid
            next
          end
        end
        high = mid
      else
        low = mid
      end
    end
    satisfied
  end
end

# rb_mutex_synchronize: lock, then unlock however the block leaves.
class Thread::Mutex
  __rpyyarv_block_only__

  # Aliases, because rb_mutex_synchronize never calls a subclass's lock.
  alias_method :__rpyyarv_lock, :lock
  alias_method :__rpyyarv_unlock, :unlock
  private :__rpyyarv_lock, :__rpyyarv_unlock

  def synchronize
    __rpyyarv_lock
    begin
      yield
    ensure
      __rpyyarv_unlock
    end
  end
end

module Kernel
  def tap
    yield self
    self
  end

  # splay!'s tree descent is a `loop do`, whose every iteration would otherwise
  # cross into rb_block_call and back through the ifunc bridge.
  def loop
    return to_enum(:loop) unless block_given?
    begin
      while true
        yield
      end
    rescue StopIteration => e
      e.result
    end
  end
end

# CRuby's own caller/caller_locations see no Ruby frames, since RPyYARV runs
# them without pushing a CRuby control frame: they answer [] or nil, and a
# `caller_locations(1, 1).first` (ActiveSupport does this per delegated method)
# raises. These read RPyYARV's own frame chain instead.
module RPyYARV
  # A Struct, not a class of its own: prelude methods get no CRuby trampoline
  # (enable_trampolines runs after this file), so an `initialize` defined here
  # would be invisible to the Class#new that CRuby runs. Nothing here is a real
  # Thread::Backtrace::Location; only #path and #lineno are widely read.
  Location = Struct.new(:path, :lineno, :label)

  class Location
    def absolute_path = path
    def base_label = label
    def to_s = "#{path}:#{lineno}:in '#{label}'"
  end

  # Every frame, innermost first. The primitive already drops this file's own
  # frames, so index 0 is the caller of Kernel#caller_locations below.
  def self.locations
    raw = __rpyyarv_backtrace__
    out = []
    i = 0
    while i < raw.length
      out << Location.new(raw[i], raw[i + 1], raw[i + 2])
      i = i + 3
    end
    out
  end

  # RPYYARV_COVERAGE=1 only; else raises NoMethodError. [live handles,
  # handle-table length, dead-handle queue length, live fiber states,
  # RPython heap bytes].
  def self.r1_stats
    __rpyyarv_r1_stats__
  end

  def self.r1_collect!
    __rpyyarv_r1_collect__
  end
end

module Kernel
  def caller_locations(start = 1, length = nil)
    if start.is_a?(Range)
      length = start.size
      start = start.begin
    end
    all = RPyYARV.locations
    # nil only once start walks off the stack, as rb_f_caller_locations answers it.
    return nil if start > all.length
    out = all[start..]
    length ? out[0, length] : out
  end

  def caller(start = 1, length = nil)
    locs = caller_locations(start, length)
    return nil unless locs
    out = []
    i = 0
    while i < locs.length
      l = locs[i]
      out << "#{l.path}:#{l.lineno}:in '#{l.label}'"
      i = i + 1
    end
    out
  end
end

