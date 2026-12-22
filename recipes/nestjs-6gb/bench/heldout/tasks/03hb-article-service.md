TypeORM (0.3+ API) + NestJS: an article listing service.

In a single ```ts code block export:
- entity `Article`: `id` (generated PK), `title` (varchar), `published` (boolean, default false), `views` (int, default 0).
  Use portable column types (the code must also work on SQLite).
- `@Injectable() class ArticleService` with constructor `(@InjectRepository(Article) private readonly repo: Repository<Article>)`
  (import `InjectRepository` from `@nestjs/typeorm`; if you prefer, you may instead take the repository as a plain constructor
  parameter without the decorator) and methods:
  - `listPublished(page: number, size: number): Promise<{ items: Article[]; total: number; page: number; size: number }>` —
    only published articles, ordered by `views` DESC then `id` ASC, using `findAndCount` with `skip`/`take`;
  - `incrementViews(id: number): Promise<void>` — atomic increment in the database (no read-modify-write); throws
    `NotFoundException` from `@nestjs/common` if no article has that id.
