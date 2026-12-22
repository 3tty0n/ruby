module Lists
  refine Enumerator::Lazy do
    alias_method :listed, :to_a
  end
end
