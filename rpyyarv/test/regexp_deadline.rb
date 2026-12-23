WORD = /\A[a-z]+\z/

def tries(list) = list.map { |s| [WORD.match?(s), s.match?(WORD)] }

LIST = ["abc", "a1", "", "\u00e9t\u00e9", "ABC"]
200.times { tries(LIST) }
p tries(LIST)
own = Regexp.new("\\A[a-z]+\\z", timeout: 5.0)
200.times { own.match?("abc") }
p own.match?("abc"), own.match?("a1"), tries(LIST)
Regexp.timeout = 3.0
200.times { tries(LIST) }
p tries(LIST), own.match?("zz"), Regexp.timeout
Regexp.timeout = 0.0001
late = begin
  Regexp.new("(?=(a+))\\1*(a|b|ab)*(\\1)c").match?("a" * 4000 + "b" * 50000 + "d")
  :finished
rescue Regexp::TimeoutError => e
  e.message
end
p late
Regexp.timeout = nil
200.times { tries(LIST) }
p tries(LIST)
begin
  WORD.match?("\xff")
rescue => e
  p e.class
end
