ioredis: a simple distributed lock.

In a single ```ts code block export `class RedisLock` with constructor `(private readonly redis: Redis)` (`Redis` from `ioredis`):
- `acquire(key: string, ttlMs: number): Promise<string | null>` — `SET key <random token> PX ttlMs NX`; returns the token,
  or `null` if the lock is held;
- `release(key: string, token: string): Promise<boolean>` — deletes the key only if it still holds this token, atomically
  with a Lua script via `eval`; returns whether it was deleted;
- `withLock<T>(key: string, ttlMs: number, fn: () => Promise<T>): Promise<T>` — throws `new Error('LOCKED')` if the lock
  cannot be acquired; otherwise runs `fn` and always releases the lock afterwards (also when `fn` throws).
