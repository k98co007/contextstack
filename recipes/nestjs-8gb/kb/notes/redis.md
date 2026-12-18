Reference notes (Redis / ioredis):
- Distributed lock pattern (Redis docs, "SET" command): acquire with `SET <lockKey> <randomToken> NX PX <ms>`. Use a key that is separate from the data key, e.g. `lock:<key>`, so readers of the data key never see the lock token. The reply is "OK" on success and nil (null) if the key already exists.
- ioredis: `await redis.set(lockKey, token, 'PX', ttlMs, 'NX')` resolves to 'OK' or null. To set a value with expiry: `await redis.set(key, value, 'PX', ttlMs)` or `'EX', seconds`.
- Safe release (Redis docs): a Lua script that deletes the key only if its value equals the token:
  `if redis.call("get", KEYS[1]) == ARGV[1] then return redis.call("del", KEYS[1]) else return 0 end`
- ioredis `eval` signature: `redis.eval(script, numberOfKeys, ...keysThenArgs)`, e.g. `await redis.eval(RELEASE, 1, lockKey, token)`. Keys and args are passed as separate arguments, not arrays. Alternatively register it once with `redis.defineCommand('releaseLock', { numberOfKeys: 1, lua: RELEASE })`.
- Imports: `import Redis from 'ioredis'` (default export) or `import { Redis } from 'ioredis'`.
- `redis.get(key)` resolves to `string | null`. An empty string is a valid cached value, so test `!== null`, not truthiness.
