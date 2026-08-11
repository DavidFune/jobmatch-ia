# gradio_ui

Interface conversacional do JobMatch AI — construída com Gradio 6 montado dentro de um FastAPI com autenticação via middleware.

## Responsabilidades

- Servir a interface de chat para o usuário final
- Autenticar usuários via Keycloak (JWT no cookie `access_token`)
- Bloquear acesso ao Gradio antes de servir qualquer JS/HTML sem token válido
- Restaurar contexto do usuário (sidebar) ao retornar ao sistema
- Encaminhar mensagens ao `agent_service` via HTTP com JWT

## Stack

| Componente | Tecnologia |
|---|---|
| Framework | FastAPI + Uvicorn |
| UI | Gradio 6.22+ |
| Auth | Keycloak JWT / HS256 dev |
| HTTP client | httpx (timeout 10min para Ollama em dev) |

## Arquitetura

```
src/
├── main.py                  # FastAPI app — monta Gradio em /app
├── config.py                # Variáveis de ambiente
├── middleware/
│   └── auth.py              # AuthMiddleware — bloqueia sem token válido
├── auth/
│   └── jwt_helper.py        # generate_dev_token() / get_keycloak_logout_url()
├── api/
│   └── agent_client.py      # send_message() + get_session() → agent_service
└── components/
    ├── chat.py              # gr.Blocks — interface principal
    └── sidebar.py           # Status da sessão (perfil, vagas, análise)
```

## Fluxo de autenticação

```
Usuário acessa http://localhost:7860/app
    ↓
AuthMiddleware (FastAPI)
    ├── Sem token → redirect 302 → login.html (Keycloak)
    └── Token válido → seta cookie HttpOnly + serve Gradio
                            ↓
                       on_load (Gradio)
                            ↓
                       Lê cookie access_token
                            ↓
                       GET /agent/session → restaura sidebar
```

## Segurança

- **AuthMiddleware** bloqueia no nível HTTP — nenhum byte do Gradio é servido sem token válido
- Token armazenado em cookie `HttpOnly` — não acessível via JavaScript (proteção XSS)
- `SameSite=Lax` no cookie — proteção básica contra CSRF
- Em dev (`ENVIRONMENT=dev`): middleware desabilitado, JWT local gerado automaticamente

## Sidebar

O sidebar exibe o estado atual da sessão restaurado via `GET /agent/session` do `agent_service`:

- **Perfil** — cadastrado e indexado ou não
- **Vagas** — quantidade cadastradas na sessão
- **Análise** — se há análise disponível para follow-up

## Rodando localmente

```bash
cd services/gradio_ui
cp .env.example .env
uv sync
PYTHONPATH=src uv run python src/main.py
# Acessa em http://localhost:7860/app
```

## Variáveis de ambiente

| Variável | Dev | Prod |
|---|---|---|
| `ENVIRONMENT` | `dev` | `prod` |
| `AGENT_SERVICE_URL` | `http://localhost:8001` | URL interna ECS |
| `JWT_SECRET` | `dev-secret` | secret gerenciado (Secrets Manager) |
| `KEYCLOAK_URL` | `http://localhost:8080` | URL do Keycloak na VPC |
| `LOGIN_PAGE_URL` | `http://localhost:5500/login.html` | URL do login em prod |
