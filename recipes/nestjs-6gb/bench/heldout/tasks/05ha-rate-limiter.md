ioredis: a fixed-window rate limiter.

In a single ```ts code block export `class FixedWindowRateLimiter` with constructor
`(private readonly redis: Redis, private readonly limit: number, private readonly windowSec: number)` (`Redis` from `ioredis`)
and

```ts
hit(key: string): Promise<{ allowed: boolean; remaining: number; resetSec: number }>
```

- the counter key is `rl:<key>`; increment it with `INCR`;
- the expiry (`windowSec`) is set only when the counter is created, atomically with the increment (MULTI/EXEC or a Lua script),
  so later hits do not extend the window;
- `allowed` is true while the count is <= `limit`; `remaining = max(0, limit - count)`; `resetSec` is the key's remaining TTL in seconds.
