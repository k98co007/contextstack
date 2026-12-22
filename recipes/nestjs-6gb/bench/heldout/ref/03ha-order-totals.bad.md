```ts
import { Column, DataSource, Entity, ManyToOne, OneToMany, PrimaryGeneratedColumn } from 'typeorm';
@Entity() export class Customer {
  @PrimaryGeneratedColumn() id: number;
  @Column({ type: 'varchar' }) name: string;
  @OneToMany(() => Order, o => o.customer) orders: Order[];
}
@Entity() export class Order {
  @PrimaryGeneratedColumn() id: number;
  @ManyToOne(() => Customer, c => c.orders, { nullable: false }) customer: Customer;
  @OneToMany(() => OrderItem, i => i.order, { cascade: true }) items: OrderItem[];
}
@Entity() export class OrderItem {
  @PrimaryGeneratedColumn() id: number;
  @ManyToOne(() => Order, o => o.items, { onDelete: 'CASCADE' }) order: Order;
  @Column({ type: 'varchar' }) sku: string;
  @Column({ type: 'int' }) quantity: number;
  @Column({ type: 'int' }) unitPriceCents: number;
}
export async function customerTotals(ds: DataSource): Promise<Array<{ customerId: number; customerName: string; totalCents: number }>> {
  const rows = await ds.getRepository(Customer).createQueryBuilder('c')
    .innerJoin('c.orders', 'o').innerJoin('o.items', 'i')
    .select('c.id', 'customerId').addSelect('c.name', 'customerName')
    .addSelect('SUM(i.quantity * i.unitPriceCents)', 'totalCents')
    .groupBy('c.id').addGroupBy('c.name')
    .orderBy('"totalCents"', 'DESC').addOrderBy('c.id', 'DESC')
    .getRawMany<{ customerId: number | string; customerName: string; totalCents: number | string }>();
  return rows.map(r => ({ customerId: Number(r.customerId), customerName: r.customerName, totalCents: Number(r.totalCents) }));
}
```
