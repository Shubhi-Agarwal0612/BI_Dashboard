\c bi_app
CREATE TABLE user_reports (
    id          serial PRIMARY KEY,
    username    text NOT NULL,
    table_name  text NOT NULL,
    reports     jsonb NOT NULL,
    is_active   boolean DEFAULT true,
    created_at  timestamp DEFAULT CURRENT_TIMESTAMP
);