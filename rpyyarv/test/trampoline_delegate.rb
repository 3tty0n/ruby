class DelegatedBase
  @@kind = "delegated"

  def kind
    @@kind
  end

  def describe
    "#{kind}/#{label}"
  end
end

def delegated_report(obj)
  "#{obj} #{obj.inspect} #{obj.plain(7)}"
end
