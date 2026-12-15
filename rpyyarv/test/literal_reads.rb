# frozen_string_literal: false

def string_read
  "猫é".size
end

def hash_read
  {a: 1, b: 2}.length
end

def empty_read
  {}.empty?
end

def first_read(x)
  [x, :last].first
end

def last_read
  [:a, :b].last
end

class LiteralKey
  attr_reader :calls

  def initialize
    @calls = 0
  end

  def hash
    @calls += 1
    123
  end
end

key = LiteralKey.new
4000.times do |i|
  raise unless string_read == 2 && "猫".length == 1 && "".empty?
  raise unless hash_read == 2 && {a: 1}.size == 1 && empty_read
  raise if {a: 1}.empty?
  raise unless {key => i}.size == 1
  raise unless first_read(key).equal?(key) && last_read == :b
  raise unless [].first.nil? && [].last.nil?
  raise unless [i, 2].first(1) == [i] && [i, 2].last(1) == [2]
end
p key.calls
GC.compact

# A replaced method can mutate and return the fresh receiver. The constant
# template must survive both the write and the next invocation.
class String
  def size
    self << "!"
  end
end
p string_read, string_read.equal?(string_read)

class Hash
  def length
    self[:c] = 3
    self
  end

  def empty?
    self
  end
end
p hash_read, hash_read.equal?(hash_read), empty_read.equal?(empty_read)

class Array
  def first
    self
  end

  def last
    self
  end
end
p first_read(7), last_read, last_read.equal?(last_read)

# Re-enter the hot sites after their core method guards have changed.
2000.times do |i|
  raise unless string_read == "猫é!"
  raise unless hash_read[:c] == 3
  raise unless empty_read.is_a?(Hash)
  raise unless first_read(i)[0] == i && last_read[1] == :b
end
