module MixWho
  def who; "MixWho"; end
end

module MixPre
  def who; "MixPre"; end
end

module MixLate
end

module MixLateBody
  def who; "MixLate"; end
end

module MixSuper
  def who; "MixSuper+" + super; end
end

module MixPreSuper
  def who; "MixPreSuper+" + super; end
end
