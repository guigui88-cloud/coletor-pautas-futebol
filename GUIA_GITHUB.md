# Guia Rápido: Colocar o Coletor no Piloto Automático (Grátis no GitHub)

Este guia leva cerca de **3 minutos** e deixa tudo rodando sozinho todo dia às **05:30 da manhã (horário de Brasília)**, mesmo com o seu Mac desligado.

---

## Passo 1 — Criar conta gratuita no GitHub
1. Acesse https://github.com/signup e crie sua conta gratuita.
2. Confirme seu e-mail.

---

## Passo 2 — Criar o repositório e subir os arquivos
Você tem duas escolhas de privacidade:

### Jeito Mais Simples (Repositório Público — 1 minuto)
> O arquivo `dossie_hoje.md` só tem links de notícias públicas e estatísticas de jogos — nada pessoal seu.
1. No GitHub, clique no **`+`** no canto superior direito → **New repository**.
2. Nome: `coletor-pautas-futebol`
3. Deixe como **Public** e clique em **Create repository**.
4. Clique em **uploading an existing file** (ou suba pelo Terminal) e arraste **todos os arquivos desta pasta** (incluindo a pasta oculta `.github/workflows/daily_dossier.yml` — no Finder do Mac, aperte `Cmd + Shift + .` para enxergar pastas que começam com ponto).
5. Clique em **Commit changes**.

### Seu link fixo do dossiê será:
```text
https://raw.githubusercontent.com/SEU_USUARIO/coletor-pautas-futebol/main/output/dossie_hoje.md
```
*(Troque `SEU_USUARIO` pelo seu nome de usuário no GitHub.)*

---

## Passo 3 — Ativar e testar o robô automático
1. No seu repositório no GitHub, clique na aba **Actions** (no topo).
2. Se aparecer um botão verde pedindo para habilitar workflows, clique nele.
3. No menu da esquerda, clique em **Gerar Dossie Diario de Pautas**.
4. Clique em **Run workflow** → **Run workflow** (botão verde).
5. Aguarde ~30 a 60 segundos até ficar com o check verde (`✅`).
6. Abra o link fixo do Passo 2 no navegador — você vai ver o dossiê completo de hoje atualizado!

---

## Passo 4 — Atualizar o comando do Grok Bot
1. Abra o arquivo `PROMPT_GROK_BOT.md` desta pasta.
2. Copie o comando, cole o seu link fixo no lugar de `[COLE_AQUI_O_LINK_DO_DOSSIE]` e salve no agendamento do seu Grok Bot.
3. Agende o Grok Bot para rodar depois das **06:00** (já que o coletor roda às **05:30**).

---

## (Opcional) Quer deixar o repositório 100% Privado usando Gist Secreto?
Se preferir deixar o repositório como **Private** e mesmo assim dar um link que o Grok Bot consegue ler sem login:
1. Acesse https://gist.github.com → crie um **Secret gist** com arquivo chamado `dossie_hoje.md` e qualquer texto dentro.
2. Copie o **ID do Gist** (o código comprido no final da URL do Gist).
3. Clique no botão **Raw** do Gist — esse link sem o hash do commit (`https://gist.githubusercontent.com/SEU_USUARIO/ID_DO_GIST/raw/dossie_hoje.md`) é o seu link fixo secreto!
4. Crie um Personal Access Token em https://github.com/settings/tokens (marque apenas a permissão **`gist`**).
5. No seu repositório privado: **Settings → Secrets and variables → Actions → New repository secret**:
   - Nome: `GIST_ID` → valor: o ID do seu Gist
   - Nome: `GIST_TOKEN` → valor: o token gerado no passo 4
6. Pronto! O GitHub Actions já está programado para atualizar esse Gist secreto automaticamente todo dia.
