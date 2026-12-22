```ts
import Redis from 'ioredis';
export class FixedWindowRateLimiter {
  constructor(private readonly redis: Redis, private readonly limit: number, private readonly windowSec: number) {}
  async hit(key: string): Promise<{ allowed: boolean; remaining: number; resetSec: number }> {
    const k = `rl:${key}`;
    const script = "local c = redis.call('INCR', KEYS[1]) if c == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end return {c, redis.call('TTL', KEYS[1])}";
    const [count, ttl] = (await this.redis.eval(script, 1, k, this.windowSec)) as [number, number];
    return { allowed: count <= this.limit, remaining: Math.max(0, this.limit - count), resetSec: ttl };
  }
}
```
