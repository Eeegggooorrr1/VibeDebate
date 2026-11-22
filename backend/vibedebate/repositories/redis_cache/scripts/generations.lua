
local result = {}
for i, key in ipairs(KEYS) do
    redis.call('SET', key, ARGV[i], 'NX', 'EX', ARGV[#KEYS + 1])
    result[i] = redis.call('GET', key)
end
return result
