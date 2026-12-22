```ts
import { Injectable, NotFoundException } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Column, Entity, PrimaryGeneratedColumn, Repository } from 'typeorm';
@Entity() export class Article {
  @PrimaryGeneratedColumn() id: number;
  @Column({ type: 'varchar' }) title: string;
  @Column({ type: 'boolean', default: false }) published: boolean;
  @Column({ type: 'int', default: 0 }) views: number;
}
@Injectable()
export class ArticleService {
  constructor(@InjectRepository(Article) private readonly repo: Repository<Article>) {}
  async listPublished(page: number, size: number) {
    const [items, total] = await this.repo.findAndCount({ where: { published: true }, order: { views: 'DESC', id: 'ASC' }, skip: (page - 1) * size, take: size });
    return { items, total, page, size };
  }
  async incrementViews(id: number): Promise<void> {
    const r = await this.repo.increment({ id }, 'views', 1);
    if (!r.affected) throw new NotFoundException(`article ${id}`);
  }
}
```
