-- The official image runs this once as the postgres administrator.
\getenv shop_password SHOP_DB_PASSWORD
CREATE ROLE azimi_shop LOGIN PASSWORD :'shop_password';
CREATE DATABASE azimi_shop OWNER azimi_shop;
REVOKE CONNECT ON DATABASE azimi_shop FROM PUBLIC;
