-- Run once as the PostgreSQL superuser:
--   psql -U postgres -h localhost -f scripts/create_database.sql
-- You will be asked to choose a password; put the same one in .env as DB_PASSWORD.

-- CREATEDB lets "manage.py test" create its temporary test database.
-- Leave it out on a production server.
CREATE ROLE chicken_shop_user LOGIN CREATEDB;
\password chicken_shop_user

CREATE DATABASE chicken_shop OWNER chicken_shop_user ENCODING 'UTF8' TEMPLATE template0;
REVOKE ALL ON DATABASE chicken_shop FROM PUBLIC;
