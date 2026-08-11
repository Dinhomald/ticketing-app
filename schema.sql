-- =====================================================================
-- Lakebase Schema — Support Ticketing System
-- Execute no SQL Editor do Lakebase (branch da sua instância).
-- Modelagem 3NF (OLTP) — não é dimensional. FK real, não SK sintética.
-- =====================================================================

-- Extensão para autenticação OAuth do service principal do App
CREATE EXTENSION IF NOT EXISTS databricks_auth;

-- ---------------------------------------------------------------------
-- Tabela principal de tickets
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS tickets (
    ticket_id    SERIAL PRIMARY KEY,
    title        VARCHAR(200)  NOT NULL,
    status       VARCHAR(20)   NOT NULL DEFAULT 'open'
                     CHECK (status IN ('open', 'in_progress', 'resolved')),
    priority     VARCHAR(10)   NOT NULL DEFAULT 'medium'
                     CHECK (priority IN ('low', 'medium', 'high')),   -- bonus: priority
    category     VARCHAR(50),                                         -- bonus: category
    created_by   VARCHAR(100)  NOT NULL,
    created_at   TIMESTAMP     NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------
-- Mensagens vinculadas a um ticket (1:N via FK real, com CASCADE)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ticket_messages (
    message_id    SERIAL PRIMARY KEY,
    ticket_id     INTEGER      NOT NULL
                      REFERENCES tickets(ticket_id) ON DELETE CASCADE,
    message_text  TEXT         NOT NULL,
    author        VARCHAR(100) NOT NULL,
    created_at    TIMESTAMP    NOT NULL DEFAULT now()
);

-- Índice: toda query de detalhe de ticket filtra por ticket_id.
-- Sem isso, é seq scan em ticket_messages a cada clique.
CREATE INDEX IF NOT EXISTS idx_ticket_messages_ticket_id
    ON ticket_messages (ticket_id);

CREATE INDEX IF NOT EXISTS idx_tickets_status
    ON tickets (status);   -- suporta o filtro por status (bonus)

-- ---------------------------------------------------------------------
-- Permissões para o service principal do App
-- Substitua <DATABRICKS_CLIENT_ID> pelo valor real (aba Environment do App)
-- ---------------------------------------------------------------------
-- SELECT databricks_create_role('<DATABRICKS_CLIENT_ID>', 'service_principal');
-- GRANT CONNECT ON DATABASE databricks_postgres TO "<DATABRICKS_CLIENT_ID>";
-- GRANT USAGE ON SCHEMA public TO "<DATABRICKS_CLIENT_ID>";
-- GRANT SELECT, INSERT, UPDATE, DELETE ON tickets, ticket_messages TO "<DATABRICKS_CLIENT_ID>";
-- GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO "<DATABRICKS_CLIENT_ID>";

-- ---------------------------------------------------------------------
-- Seed data — 3 tickets, status distintos, 2+ mensagens cada
-- ---------------------------------------------------------------------
INSERT INTO tickets (title, status, priority, category, created_by, created_at) VALUES
('Não consigo acessar o VPN corporativo', 'open',        'high',   'network', 'ronaldo.maldonado', now() - interval '3 days'),
('Erro ao gerar relatório no Power BI',    'in_progress', 'medium', 'bi',      'paulo.marques',     now() - interval '2 days'),
('Solicitação de acesso ao Airflow',       'resolved',    'low',    'access',  'duda.silva',        now() - interval '5 days');

INSERT INTO ticket_messages (ticket_id, message_text, author, created_at) VALUES
(1, 'VPN cai após 2 minutos conectado, aconteceu hoje de manhã.', 'ronaldo.maldonado', now() - interval '3 days'),
(1, 'Time de infra já está verificando o certificado do gateway.', 'suporte.ti',        now() - interval '2 days 20 hours'),

(2, 'Dashboard trava ao aplicar o Field Parameter Bruto/Líquido.', 'paulo.marques', now() - interval '2 days'),
(2, 'Reproduzido. Provável timeout de query no dataset Gold.',     'ronaldo.maldonado', now() - interval '1 day 12 hours'),

(3, 'Preciso de acesso de leitura ao Airflow para acompanhar o DAG dw_master.', 'duda.silva', now() - interval '5 days'),
(3, 'Acesso liberado, role read-only criada.', 'ronaldo.maldonado', now() - interval '4 days');
