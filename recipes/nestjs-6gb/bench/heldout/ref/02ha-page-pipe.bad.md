```ts
import { BadRequestException, Injectable, PipeTransform } from '@nestjs/common';
export interface PageQuery { page: number; size: number; offset: number }
@Injectable()
export class ParsePageQueryPipe implements PipeTransform<{ page?: string; size?: string }, PageQuery> {
  transform(value: { page?: string; size?: string }): PageQuery {
    const page = this.parse('page', value?.page, 1, 1, Number.MAX_SAFE_INTEGER);
    const size = this.parse('size', value?.size, 20, 1, 100);
    return { page, size, offset: (page - 1) * size };
  }
  private parse(name: string, raw: string | undefined, def: number, min: number, max: number): number {
    if (raw === undefined || raw === '') return def;
    if (Number.isNaN(Number(raw))) throw new BadRequestException(`${name} must be an integer`);
    const n = Number(raw);
    if (n < min || n > max) throw new BadRequestException(`${name} must be between ${min} and ${max}`);
    return n;
  }
}
```
