-- The assistant's own login. It can read three views and nothing else.

create role ai_reader login password 'ai_reader';

-- New roles get CONNECT and access to the public schema by default. Take that away first.
revoke all on database erp from public;
revoke all on schema public from public;

grant connect on database erp to ai_reader;
grant usage on schema public to ai_reader;
grant select on v_sales, v_customers, v_products to ai_reader;

-- Extra safety. The grants above are what matter; these cost nothing.
alter role ai_reader set default_transaction_read_only = on;
alter role ai_reader set statement_timeout = '5s';
alter role ai_reader connection limit 5;

-- erp_app still needs its own access.
grant connect on database erp to erp_app;
grant usage on schema public to erp_app;
