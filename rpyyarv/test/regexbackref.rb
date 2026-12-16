
p("hello world" =~ /wor(ld)/)
p Regexp.last_match
p Regexp.last_match(1)
p($~ && $~[0])
p $1

p("hello world" =~ /zzz/)
p Regexp.last_match
p $~

p(/wor(ld)/ =~ "hello world")
p Regexp.last_match(1)

case "HELLO"
when /^[A-Z]+$/ then p :upper
else p :other
end
p Regexp.last_match
p(/^[A-Z]+$/ === "hello")
p Regexp.last_match

"c(a)t" =~ /c(.)t/ rescue nil
"cat" =~ /c(.)t/
p Regexp.last_match(0)
p Regexp.last_match(1)
p Regexp.last_match(2)
p Regexp.last_match(99)
p Regexp.last_match(-1)

"var = val" =~ /(?<lhs>\w+)\s*=\s*(?<rhs>\w+)/
p Regexp.last_match(1)
p Regexp.last_match(2)
p Regexp.last_match(:lhs)

p "hello world".gsub(/o/, "0")
p Regexp.last_match
s2 = +"hello world"
p s2.sub!(/o/, "0")
p Regexp.last_match(0)
p "no match here".sub(/zzz/, "0")
p Regexp.last_match

md = "hello world".match(/wor(ld)/)
p md[0]
p md[1]
p "hello world".match(/zzz/)

def shop_filter(str)
  str =~ /(\w+): (\w+)/ ? [Regexp.last_match(1), Regexp.last_match(2)] : nil
end
p shop_filter("key: value")
p shop_filter("no match")

class MyStr < String; end
p(MyStr.new("hello world") =~ /wor(ld)/)
p Regexp.last_match(1)

class String
  alias_method :orig_eq_tilde, :=~
  def =~(other)
    :patched
  end
end
p("hello" =~ /h/)
class String
  remove_method :=~
  alias_method :=~, :orig_eq_tilde
end

class MyRe < Regexp; end
p(MyRe.new("wor(ld)") =~ "hello world")
p Regexp.last_match(1)
