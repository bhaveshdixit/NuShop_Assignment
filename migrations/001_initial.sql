CREATE TABLE IF NOT EXISTS schema_migrations (version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS products (
 product_id text PRIMARY KEY, title text NOT NULL, brand text, category text,
 category_path jsonb NOT NULL, attributes jsonb NOT NULL, option_types jsonb NOT NULL,
 description text NOT NULL, facts jsonb NOT NULL, sources jsonb NOT NULL
);
CREATE TABLE IF NOT EXISTS variants (
 sku text PRIMARY KEY, product_id text NOT NULL REFERENCES products(product_id) ON DELETE CASCADE,
 options jsonb NOT NULL, mrp numeric, price numeric NOT NULL, stock integer NOT NULL,
 facts jsonb NOT NULL, sources jsonb NOT NULL
);
CREATE INDEX IF NOT EXISTS variants_price_stock_idx ON variants (price, stock);
CREATE INDEX IF NOT EXISTS variants_product_idx ON variants (product_id);
CREATE INDEX IF NOT EXISTS products_category_idx ON products (category);
CREATE INDEX IF NOT EXISTS products_facts_idx ON products USING gin (facts);
CREATE INDEX IF NOT EXISTS variants_facts_idx ON variants USING gin (facts);
CREATE TABLE IF NOT EXISTS articles (
 article_id text PRIMARY KEY, title text NOT NULL, url text NOT NULL, status text NOT NULL,
 version integer NOT NULL, last_updated date NOT NULL
);
CREATE TABLE IF NOT EXISTS sections (
 id text PRIMARY KEY, article_id text NOT NULL REFERENCES articles(article_id) ON DELETE CASCADE,
 heading text, url text NOT NULL, body text NOT NULL,
 search_vector tsvector GENERATED ALWAYS AS (to_tsvector('english', coalesce(heading,'') || ' ' || body)) STORED
);
CREATE INDEX IF NOT EXISTS sections_search_idx ON sections USING gin (search_vector);
CREATE INDEX IF NOT EXISTS articles_status_idx ON articles (status);
