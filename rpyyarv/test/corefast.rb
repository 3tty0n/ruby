def run(n)
  r = nil
  n.times { r = yield }
  r
end

# Hoisted: a String literal allocated in the loop hits the known GC flake.
sj = "\x82\xa0\x82\xa2".dup.force_encoding("Shift_JIS")
sj2 = "\xa2".dup.force_encoding("Shift_JIS")
sj3 = "\xa0\x82".dup.force_encoding("Shift_JIS")
abc = "abc"
xxab = "xxab"
mixed = "xxéab"
cafe = "café"
eacute = "é"
hw = "héllo wörld"
orr = "ör"
bad = "ab\xffc"
ff = "\xff"
c = "c"
empty = ""
abcd = "abcd"
bar = "_bar"
utf16 = "é".encode("UTF-16LE")

cases = [
  -> { Thread.current == Thread.main },
  -> { Fiber.current.alive? },
  -> { /ab/.match?(xxab) },
  -> { /ab/.match?(mixed) },
  -> { /\A[a-z]+\z/.match?(abc) },
  -> { /b/.match?(nil) },
  -> { :foo_bar.end_with?(bar) },
  -> { cafe.end_with?(eacute) },
  -> { abc.end_with?(empty) },
  -> { abc.end_with?(abcd) },
  -> { sj.end_with?(sj2) },
  -> { hw.include?(orr) },
  -> { abc.include?(empty) },
  -> { sj.include?(sj3) },
  -> { bad.include?(c) },
  -> { abc.include?(ff) },
]
cases.each { |l| p run(3000, &l) }

begin
  run(3000) { abc.end_with?(utf16) }
rescue => e
  p e.class
end

class Regexp
  def match?(s) = :redef
end
class Symbol
  def end_with?(s) = :redef
end
class String
  def include?(s) = :redef
end
class << Thread
  def current = :redef
end
cases.first(12).each { |l| p run(3000, &l) }
