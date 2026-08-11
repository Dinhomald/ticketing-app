# Support Ticketing System — Lakebase + Databricks Apps

App publicado: https://ticketing-app-7474655499811878.aws.databricksapps.com

## Screenshots

![Lista de tickets](screenshots/app.png)
![Tickets no Lakebase](screenshots/Lakebase_tickets_Screenshot.png)
![Mensagens de um ticket no Lakebase](screenshots/Lakebase_ticket_messages_Screenshot.png)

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

## Reflexão

O mais difícil foi debugar a conexão OAuth com o Lakebase. O erro era sempre a
mesma mensagem genérica não importava o que estivesse errado (host errado,
nome de endpoint incorreto, role faltando, erro de digitação no client id),
então tive que checar cada peça uma por uma até achar o problema. É bem
diferente do que faço no dia a dia com o DW em Oracle, que é batch load e
SCD2 com consistência eventual — Lakebase é Postgres de verdade, com
escrita transacional instantânea e foreign keys reais, construído pra uma
aplicação que lê e escreve linha a linha, não pra queries analíticas sobre
milhões de registros. A próxima coisa que eu adicionaria é login de verdade
em vez de campos de nome livre, e paginação assim que a lista de tickets
crescer.
