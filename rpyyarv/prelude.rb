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
  def even? = self & 1 == 0
  def odd? = self & 1 == 1
end

module Enumerable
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
    a = self.to_a
    j = 0
    while j < a.length
      yield a[j]
      j = j + 1
    end
    self
  end
end

class Array
  __rpyyarv_block_only__

  alias_method :__rpyyarv_c_sum, :sum
  alias_method :__rpyyarv_c_rindex, :rindex
  private :__rpyyarv_c_sum, :__rpyyarv_c_rindex
  alias_method :__rpyyarv_bsearch_index, :bsearch_index

  def sum(init = 0)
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
        f = v.to_f
        c = 0.0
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
          elsif x - x != 0.0
            f = f - f != 0.0 && (x < 0.0) != (f < 0.0) ? Float::NAN : x
          elsif f - f != 0.0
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

  def all?(pat = (no_pat = true; nil))
    return __rpyyarv_c_all?(pat) { |*e| yield(*e) } unless no_pat
    each do |*e; argc|
      return false unless (argc == 1 ? yield(e) : yield(*e))
    end
    true
  end

  def each_cons(n)
    return __rpyyarv_c_each_cons(n) { |a| yield a } unless n.is_a?(Integer) && n > 0 && n <= 4611686018427387903
    s = respond_to?(:size) ? size : nil
    return self if s.is_a?(Integer) && n > s
    buf = []
    k = 0
    pair = n == 2 && __rpyyarv_pair_yield__
    each do |*e; argc|
      buf << e
      if buf.length - k > n
        k = k + 1
      end
      if buf.length - k == n
        if pair
          yield buf[k], buf[k + 1]
        else
          yield buf[k, n]
        end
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
    each do |*e; argc|
      v = argc == 0 ? yield : yield(e)
      if first
        first = false
        best_v = v
        best = e
      else
        c = v <=> best_v
        if c.nil?
          pair = [v, best_v]
          pair.max
          raise ArgumentError, "comparison of #{v.class} with #{best_v.inspect} failed"
        end
        if c > 0
          best_v = v
          best = e
        end
      end
    end
    best
  end
end

class Hash
  __rpyyarv_block_only__

  alias_method :__rpyyarv_c_any?, :any?
  alias_method :__rpyyarv_c_transform_keys, :transform_keys
  alias_method :__rpyyarv_c_transform_keys!, :transform_keys!
  private :__rpyyarv_c_any?, :__rpyyarv_c_transform_keys, :__rpyyarv_c_transform_keys!

  def any?(pat = (no_pat = true; nil))
    return __rpyyarv_c_any?(pat) { |*a| yield(*a) } unless no_pat
    t = __rpyyarv_hash_begin__(self)
    begin
      i = -1
      if __rpyyarv_pair_yield__
        while (i = __rpyyarv_hash_next__(self, t, i)) >= 0
          return true if yield __rpyyarv_hash_key__(self, i), __rpyyarv_hash_value__(self, i)
        end
      else
        while (i = __rpyyarv_hash_next__(self, t, i)) >= 0
          return true if yield [__rpyyarv_hash_key__(self, i), __rpyyarv_hash_value__(self, i)]
        end
      end
    ensure
      __rpyyarv_hash_end__(self, t)
    end
    false
  end

  def transform_keys(map = (no_map = true; nil))
    return __rpyyarv_c_transform_keys(map) { |k| yield k } unless no_map
    out = {}
    t = __rpyyarv_hash_begin__(self)
    begin
      i = -1
      while (i = __rpyyarv_hash_next__(self, t, i)) >= 0
        k = __rpyyarv_hash_key__(self, i)
        v = __rpyyarv_hash_value__(self, i)
        out[yield(k)] = v
      end
    ensure
      __rpyyarv_hash_end__(self, t)
    end
    out
  end

  def transform_keys!(trans = (no_trans = true; nil))
    return __rpyyarv_c_transform_keys!(trans) { |k| yield k } unless no_trans
    __rpyyarv_hash_modify__(self)
    if __rpyyarv_hash_size__(self) > 0
      pairs = []
      t = __rpyyarv_hash_begin__(self)
      begin
        i = -1
        while (i = __rpyyarv_hash_next__(self, t, i)) >= 0
          pairs << __rpyyarv_hash_key__(self, i) << __rpyyarv_hash_value__(self, i)
        end
      ensure
        __rpyyarv_hash_end__(self, t)
      end
      new_keys = {}
      i = 0
      while i < pairs.length
        key = pairs[i]
        new_key = yield key
        __rpyyarv_hash_remove__(self, key) unless __rpyyarv_hash_has_key__(new_keys, key)
        __rpyyarv_hash_store__(self, new_key, pairs[i + 1])
        __rpyyarv_hash_store__(new_keys, new_key, nil)
        i = i + 2
      end
    end
    __rpyyarv_hash_compact__(self)
    self
  end

  def each
    t = __rpyyarv_hash_begin__(self)
    begin
      i = -1
      if __rpyyarv_pair_yield__
        while (i = __rpyyarv_hash_next__(self, t, i)) >= 0
          yield __rpyyarv_hash_key__(self, i), __rpyyarv_hash_value__(self, i)
        end
      else
        while (i = __rpyyarv_hash_next__(self, t, i)) >= 0
          yield [__rpyyarv_hash_key__(self, i), __rpyyarv_hash_value__(self, i)]
        end
      end
    ensure
      __rpyyarv_hash_end__(self, t)
    end
    self
  end
  alias_method :each_pair, :each

  def each_key
    t = __rpyyarv_hash_begin__(self)
    begin
      i = -1
      while (i = __rpyyarv_hash_next__(self, t, i)) >= 0
        yield __rpyyarv_hash_key__(self, i)
      end
    ensure
      __rpyyarv_hash_end__(self, t)
    end
    self
  end

  def select
    h = __rpyyarv_hash_dup__(self)
    t = __rpyyarv_hash_begin__(h)
    begin
      i = -1
      while (i = __rpyyarv_hash_next__(h, t, i)) >= 0
        unless yield __rpyyarv_hash_key__(h, i), __rpyyarv_hash_value__(h, i)
          __rpyyarv_hash_delete__(h, t, i)
        end
      end
    ensure
      __rpyyarv_hash_end__(h, t)
    end
    __rpyyarv_hash_compact__(h)
    h
  end
  alias_method :filter, :select

  def reject
    h = __rpyyarv_hash_dup__(self)
    t = __rpyyarv_hash_begin__(h)
    begin
      i = -1
      while (i = __rpyyarv_hash_next__(h, t, i)) >= 0
        if yield __rpyyarv_hash_key__(h, i), __rpyyarv_hash_value__(h, i)
          __rpyyarv_hash_delete__(h, t, i)
        end
      end
    ensure
      __rpyyarv_hash_end__(h, t)
    end
    __rpyyarv_hash_compact__(h)
    h
  end

  def delete_if
    __rpyyarv_hash_modify__(self)
    t = __rpyyarv_hash_begin__(self)
    begin
      i = -1
      while (i = __rpyyarv_hash_next__(self, t, i)) >= 0
        if yield __rpyyarv_hash_key__(self, i), __rpyyarv_hash_value__(self, i)
          __rpyyarv_hash_modify__(self)
          __rpyyarv_hash_delete__(self, t, i)
        end
      end
    ensure
      __rpyyarv_hash_end__(self, t)
    end
    __rpyyarv_hash_compact__(self)
    self
  end

  def reject!
    __rpyyarv_hash_modify__(self)
    n = __rpyyarv_hash_size__(self)
    return nil if n == 0
    t = __rpyyarv_hash_begin__(self)
    begin
      i = -1
      while (i = __rpyyarv_hash_next__(self, t, i)) >= 0
        if yield __rpyyarv_hash_key__(self, i), __rpyyarv_hash_value__(self, i)
          __rpyyarv_hash_modify__(self)
          __rpyyarv_hash_delete__(self, t, i)
        end
      end
    ensure
      __rpyyarv_hash_end__(self, t)
    end
    n == __rpyyarv_hash_size__(self) ? nil : self
  end

  def keep_if
    __rpyyarv_hash_modify__(self)
    t = __rpyyarv_hash_begin__(self)
    begin
      i = -1
      while (i = __rpyyarv_hash_next__(self, t, i)) >= 0
        unless yield __rpyyarv_hash_key__(self, i), __rpyyarv_hash_value__(self, i)
          __rpyyarv_hash_modify__(self)
          __rpyyarv_hash_delete__(self, t, i)
        end
      end
    ensure
      __rpyyarv_hash_end__(self, t)
    end
    self
  end

  def select!
    __rpyyarv_hash_modify__(self)
    n = __rpyyarv_hash_size__(self)
    return nil if n == 0
    t = __rpyyarv_hash_begin__(self)
    begin
      i = -1
      while (i = __rpyyarv_hash_next__(self, t, i)) >= 0
        unless yield __rpyyarv_hash_key__(self, i), __rpyyarv_hash_value__(self, i)
          __rpyyarv_hash_modify__(self)
          __rpyyarv_hash_delete__(self, t, i)
        end
      end
    ensure
      __rpyyarv_hash_end__(self, t)
    end
    n == __rpyyarv_hash_size__(self) ? nil : self
  end
  alias_method :filter!, :select!

  def each_value
    t = __rpyyarv_hash_begin__(self)
    begin
      i = -1
      while (i = __rpyyarv_hash_next__(self, t, i)) >= 0
        yield __rpyyarv_hash_value__(self, i)
      end
    ensure
      __rpyyarv_hash_end__(self, t)
    end
    self
  end
end

class Range
  __rpyyarv_block_only__

  alias_method :__rpyyarv_c_bsearch, :bsearch
  private :__rpyyarv_c_bsearch

  def bsearch
    low = self.begin
    high = self.end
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

class Thread::Mutex
  __rpyyarv_block_only__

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

module RPyYARV
  Location = Struct.new(:path, :lineno, :label)

  class Location
    def absolute_path = path
    def base_label = label
    def to_s = "#{path}:#{lineno}:in '#{label}'"
  end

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

