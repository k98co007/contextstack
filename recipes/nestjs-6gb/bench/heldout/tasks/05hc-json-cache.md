ioredis: a JSON cache with prefix invalidation.

In a single ```ts code block export `class JsonCache` with constructor `(private readonly redis: Redis, private readonly prefix: string)`
(`Redis` from `ioredis`); every key is stored as `<prefix>:<key>`:
- `get<T>(key: string): Promise<T | null>` — parses stored JSON; `null` if missing;
- `set(key: string, value: unknown, ttlSec: number): Promise<void>` — JSON with an expiry in seconds;
- `getOrLoad<T>(key: string, ttlSec: number, loader: () => Promise<T>): Promise<T>` — returns the cached value, or calls
  `loader` once, stores the result and returns it;
- `invalidatePrefix(): Promise<number>` — deletes every key that starts with `<prefix>:` using `SCAN` with a `MATCH`
  pattern (never `KEYS`), and returns how many keys were deleted.
