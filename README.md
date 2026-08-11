# Support Ticketing System — Lakebase + Databricks Apps

## Estrutura
```
ticketing-app/
├── app.py            # Flask: rotas + pool de conexão com token OAuth rotativo
├── app.yaml           # Config do Databricks App (comando + env vars)
├── requirements.txt
├── schema.sql          # DDL + GRANTs + seed data
├── templates/
│   ├── base.html
│   ├── index.html      # lista, filtro por status, stats, form de criação
│   └── ticket.html      # detalhe, mensagens, mudança de status, delete
└── README.md
```

## Passo a passo de deploy

### 1. Criar o App (sem deploy ainda)
No workspace: **Apps → Create app → em branco** (não use o template pronto).
Anote o `DATABRICKS_CLIENT_ID` na aba **Environment** do App — é o seu `PGUSER`.

### 2. Criar o projeto Lakebase
**App switcher → Lakebase Postgres → Create project.** Aceite os defaults
(branch `production`, database `databricks_postgres`, Postgres 17).

### 3. Rodar o schema.sql
No **SQL Editor** do Lakebase, cole o conteúdo de `schema.sql`, substitua
`<DATABRICKS_CLIENT_ID>` pelo valor do passo 1 nas linhas de `GRANT`
(estão comentadas no arquivo — descomente antes de rodar) e execute.

### 4. Preencher app.yaml
No modal **Connect** do Lakebase (opção "Parameters only"), copie `PGHOST` e
o `ENDPOINT_NAME` (aba Computes do branch → Get ID → Copy resource name).
Preencha os placeholders em `app.yaml`.

### 5. Testar localmente
```bash
databricks auth login
export PGHOST="<endpoint-hostname>"
export PGDATABASE="databricks_postgres"
export PGUSER="seu.email@empresa.com"   # local usa SEU usuário, não o service principal
export PGPORT="5432"
export PGSSLMODE="require"
export ENDPOINT_NAME="<endpoint-name>"
export FLASK_SECRET_KEY="dev"

pip install -r requirements.txt
python app.py
# http://localhost:8000
```

### 6. Deploy
```bash
databricks sync . /Workspace/Users/<seu-email>/ticketing-app
databricks apps deploy <nome-do-app> --source-code-path /Workspace/Users/<seu-email>/ticketing-app
```

### 7. Checklist de validação
- [ ] Tickets existentes carregam da tela inicial
- [ ] Criar novo ticket funciona e reflete no Lakebase
- [ ] Adicionar mensagem funciona
- [ ] Mudar status funciona
- [ ] Dados persistem após refresh (prova de que não é estado em memória)
- [ ] Filtro por status funciona
- [ ] Delete pede confirmação antes de excluir

## Bonus implementados
- Priority e category nas tickets
- Filtro por status
- Validação de input (título/autor obrigatórios, tamanho máx, prioridade dentro do CHECK)
- Estatísticas (contagem por status no topo)
- Delete com `confirm()` no client-side + `ON DELETE CASCADE` no schema
- Dark UI custom (sem framework CSS externo)

## Rascunho da reflexão (personalize com sua experiência real)
- **Parte mais difícil:** a rotação de token OAuth — diferente de uma connection
  string estática, cada nova conexão do pool precisa chamar
  `generate_database_credential()` porque o token expira em 60 min. Isso muda o
  padrão de connection pooling em relação ao que eu uso com Oracle no DW.
- **Lakebase vs tabela analítica tradicional:** o meu DW é otimizado para leitura
  em lote e MERGE incremental por watermark, com modelagem dimensional (fato/dimensão,
  SK, SCD2). Lakebase é Postgres OLTP de verdade — CRUD linha a linha, FK real,
  transação ACID por request, sem necessidade de reprocessar um DAG inteiro para
  refletir uma mudança. São dois motores para dois propósitos: operacional vs analítico.
- **Próxima feature:** autenticação real por usuário (hoje `created_by`/`author` são
  campos livres) e paginação na listagem de tickets.
