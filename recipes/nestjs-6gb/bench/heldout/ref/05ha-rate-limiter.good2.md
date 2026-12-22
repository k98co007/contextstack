```ts
import Redis from 'ioredis';
export class FixedWindowRateLimiter {
  constructor(private readonly redis: Redis, private readonly limit: number, private readonly windowSec: number) {}
  async hit(key: string): Promise<{ allowed: boolean; remaining: number; resetSec: number }> {
    const k = `rl:${key}`;
    const res = await this.redis.multi().incr(k).expire(k, this.windowSec, 'NX').ttl(k).exec();
    if (!res) throw new Error('aborted');
    const count = Number(res[0][1]), ttl = Number(res[2][1]);
    return { allowed: count <= this.limit, remaining: Math.max(0, this.limit - count), resetSec: ttl };
  }
}
```
