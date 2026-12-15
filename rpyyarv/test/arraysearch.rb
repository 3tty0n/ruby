# Both iterators read Array storage even when a subclass overrides accessors.
class SearchArray < Array
  def [](i) = raise("overridden []")
  def length = raise("overridden length")
end

a = SearchArray.new([1, 3, 5, 7, 9])
2000.times do
  raise unless a.bsearch_index { |x| x >= 4 } == 2
  raise unless a.bsearch_index { |x| 7 - x } == 3
  raise unless a.bsearch_index { |x| x > 9 }.nil?
end
raise unless a.bsearch_index { |x| 3.0 - x } == 1
raise unless a.bsearch_index { |x| (5 - x) * (1 << 80) } == 2
raise unless a.bsearch_index { nil }.nil?
raise unless a.bsearch_index { break :stop } == :stop
raise unless a.bsearch_index.each { |x| x >= 5 } == 2
raise unless [].bsearch_index { raise }.nil?
begin
  a.bsearch_index { :invalid }
  raise "missing type error"
rescue TypeError => e
  puts e.message
end
begin
  a.bsearch_index { Float::NAN }
  raise "missing comparison error"
rescue ArgumentError => e
  puts e.message
end

# Search keeps the initial upper bound even when a yield shrinks the array.
b = [1, 2, 3, 4]
raise unless b.bsearch_index { |x| b.clear; x.nil? } == 3

seen = []
enum = a.reverse_each
raise unless enum.size == 5
raise unless a.reverse_each { |x| break x } == 9
r = a.reverse_each do |x|
  seen << x
  a.pop(3) if x == 9
  a << 10 if x == 3
end
raise unless r.equal?(a) && seen == [9, 3, 1]
raise unless enum.size == 3 && enum.to_a == [10, 3, 1]
puts 'ok'
