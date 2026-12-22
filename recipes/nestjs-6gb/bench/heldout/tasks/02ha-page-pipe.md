NestJS 11: write a pipe for pagination query parameters.

Export `class ParsePageQueryPipe implements PipeTransform` that receives the raw query object
`{ page?: string; size?: string }` and returns `{ page: number; size: number; offset: number }`:
- defaults: page 1, size 20; `offset = (page - 1) * size`;
- `page` and `size` must be integers written in decimal digits only (e.g. "2", not "2.5", "abc" or "1e2");
- `page >= 1`, `1 <= size <= 100`;
- anything invalid throws `BadRequestException` from `@nestjs/common` with a message that names the bad parameter.

Make it `@Injectable()`. Put the whole solution in a single ```ts code block.
