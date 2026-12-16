module SharedCRubyRef
  refine SharedCRubyMax do
    def max = [:crubydef, super]
  end
end
