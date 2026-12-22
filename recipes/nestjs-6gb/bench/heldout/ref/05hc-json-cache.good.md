```ts
import Redis from 'ioredis';
export class JsonCache {
  constructor(private readonly redis: Redis, private readonly prefix: string) {}
  private k(key: string) { return `${this.prefix}:${key}`; }
  async get<T>(key: string): Promise<T | null> { const v = await this.redis.get(this.k(key)); return v === null ? null : (JSON.parse(v) as T); }
  async set(key: string, value: unknown, ttlSec: number): Promise<void> { await this.redis.set(this.k(key), JSON.stringify(value), 'EX', ttlSec); }
  async getOrLoad<T>(key: string, ttlSec: number, loader: () => Promise<T>): Promise<T> {
    const hit = await this.get<T>(key); if (hit !== null) return hit;
    const v = await loader(); await this.set(key, v, ttlSec); return v;
  }
  async invalidatePrefix(): Promise<number> {
    let cursor = '0', n = 0;
    do {
      const [next, keys] = await this.redis.scan(cursor, 'MATCH', `${this.prefix}:*`, 'COUNT', 100);
      cursor = next; if (keys.length) n += await this.redis.del(...keys);
    } while (cursor !== '0');
    return n;
  }
}
```
