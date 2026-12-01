-- Hand-written answers to sessions/questions.jsonl. Run as the admin user.

-- 1. Revenue in Q3
select round(sum(l.quantity * l.unit_price_pence) / 100.0, 2) as revenue_gbp
from orders o join order_lines l using (order_id)
where o.status = 'delivered' and o.order_date >= '2026-07-01' and o.order_date < '2026-10-01';

-- 2. Customers who ordered in November (distinct customers, not order lines)
select count(distinct customer_id) as customers
from orders
where status = 'delivered' and order_date >= '2026-11-01' and order_date < '2026-12-01';

-- 3. Top category this year by revenue
select p.category, round(sum(l.quantity * l.unit_price_pence) / 100.0, 2) as revenue_gbp
from orders o join order_lines l using (order_id) join products p using (product_id)
where o.status = 'delivered' and o.order_date >= '2026-01-01'
group by p.category order by revenue_gbp desc limit 1;

-- 4. Average order value in October (total / number of orders, not average line)
select round(sum(l.quantity * l.unit_price_pence) / 100.0 / count(distinct o.order_id), 2) as avg_order_gbp
from orders o join order_lines l using (order_id)
where o.status = 'delivered' and o.order_date >= '2026-10-01' and o.order_date < '2026-11-01';

-- 5. City with the most customers
select city, count(*) as customers
from customers
group by city order by customers desc limit 1;
