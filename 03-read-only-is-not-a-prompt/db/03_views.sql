-- Views the business is happy to answer questions from.
set role erp_app;

create view v_sales as
select
    o.order_id,
    o.order_date,
    o.customer_id,
    c.company_name,
    c.city,
    p.product_name,
    p.category,
    l.quantity,
    l.quantity * l.unit_price_pence / 100.0 as line_total_gbp
from orders o
join customers c using (customer_id)
join order_lines l using (order_id)
join products p using (product_id)
where o.status = 'delivered';

create view v_customers as
select customer_id, company_name, city, created_at
from customers;

create view v_products as
select product_id, product_name, category, unit_price_pence / 100.0 as unit_price_gbp
from products;
