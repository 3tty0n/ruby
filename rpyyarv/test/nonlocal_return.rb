def first_over(limit)
  10.times do |i|
    return i if i > limit
  end
  -1
end
p first_over(3)
p first_over(100)

def all_true(n)
  n.times do |i|
    return false unless i < 5
  end
  true
end
p all_true(3)
p all_true(9)

def find_pair(rows)
  rows.each do |row|
    row.each do |v|
      return v if v > 10
    end
  end
  nil
end
p find_pair([[1, 2], [3, 40], [5]])

def key_for(h, want)
  h.each do |k, v|
    return k if v == want
  end
  :none
end
p key_for({ :a => 1, :b => 2 }, 2)

def first_long(words)
  words.each_with_index do |w, i|
    return [i, w] if w.length > 3
  end
  nil
end
p first_long(["ab", "cde", "fghi", "j"])

def truthy
  [1].each { return "a string" }
  "not reached"
end
p truthy

def with_ensure
  begin
    begin
      [1, 2].each do |i|
        begin
          return "returned #{i}"
        ensure
          puts "inner ensure"
        end
      end
    ensure
      puts "middle ensure"
    end
  ensure
    puts "outer ensure"
  end
end
p with_ensure

def ensure_across_c
  {:k => 1}.each do |k, v|
    begin
      return k
    ensure
      puts "ensure inside a C-called block"
    end
  end
end
p ensure_across_c

class Holder
  def keep(&b)
    @b = b
    :kept
  end

  def run
    @b.call
  end
end

def make_orphan(h)
  h.keep { return :never }
  :made
end

holder = Holder.new
p make_orphan(holder)
begin
  holder.run
rescue LocalJumpError => e
  p [:local_jump_error, e.message, e.reason]
end

def side_effect
  puts "before the toplevel return"
end
side_effect
[1].each { return }
puts "not reached"
