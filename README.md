# RotaCerta · Guia para a entrevista

Aplicação local que sincroniza as entregas da conta autenticada da RotaCerta e permite consultar o status e o histórico pelo navegador. A [versão humana](rotacerta-humano/README.md) usa tipagem explícita, docstrings e verificações de qualidade. A [versão compacta](rotacerta-ia/README.md) oferece as mesmas funções com menos tokens. O roteiro abaixo usa a versão humana.

## 1. Instale e execute do zero

O desafio pede uma execução com banco vazio e recomenda Docker Compose. Use o **caminho A** para a
demonstração ou o **caminho B** para instalar Python, PostgreSQL e as dependências em um ambiente
virtual. Faça apenas um caminho por ensaio. Ambos começam com um banco novo.

### Caminho A — Docker Compose

Em Ubuntu ou Debian, instale o Git e os certificados HTTPS:

```sh
sudo apt update
sudo apt install -y git ca-certificates curl
```

Instale o Docker Engine e o plugin Docker Compose v2 pelo repositório oficial da sua distribuição.
Siga o procedimento para configurar o repositório de pacotes e instalar `docker-compose-plugin`.
Em uma distribuição com systemd, inicie o serviço com `sudo systemctl start docker`.
[Ubuntu](https://docs.docker.com/engine/install/ubuntu/) · [Debian](https://docs.docker.com/engine/install/debian/) · [Outros sistemas](https://docs.docker.com/get-docker/)

Confira a instalação e o acesso ao serviço:

```sh
git --version
docker compose version
docker info --format '{{.ServerVersion}}'
```

Se o último comando retornar erro de permissão no socket, no terminal do sistema tente `sudo docker info --format '{{.ServerVersion}}'`. Se funcionar, use `sudo` nos comandos Docker abaixo. Se o terminal integrado bloquear `sudo` por `no new privileges`, use o terminal do sistema para o Compose e deixe o código aberto no editor.

#### Configure a conta

```sh
git clone https://github.com/everton-andrade/rotacerta.git
cd rotacerta/rotacerta-humano
cp -n .env.example .env
```

Se já tiver clonado o repositório, atualize-o com `git pull --ff-only` na raiz. Edite o **`.env` local** e mantenha esse arquivo fora do compartilhamento de tela:

```dotenv
POSTGRES_PASSWORD=escolha-uma-senha-local-para-o-banco
APP_PORT=3001
SYNC_INTERVAL=15
ROTA_FONTE=portal
ROTA_VOLUME=dados-portal
ROTA_LOGIN=
ROTA_SENHA=
```

Preencha `ROTA_LOGIN` e `ROTA_SENHA` com a conta do portal. A senha do PostgreSQL é local e deve ser definida antes de criar o volume. Se uma senha contiver `$` ou `#`, coloque o valor entre aspas simples no `.env`.

#### Comprove que o banco começa vazio

Escolha um nome de projeto inédito. O exemplo usa `rotacerta-ensaio`. Use sempre o mesmo nome nos comandos de uma execução. Para repetir do zero, troque esse nome em todos eles.

```sh
docker compose -p rotacerta-ensaio up -d --wait db
docker compose -p rotacerta-ensaio exec -T db psql -U rotacerta -d rotacerta -Atc "SELECT count(*) FROM entregas"
```

A segunda linha deve imprimir **`0`**. Se imprimir outro valor, o nome do projeto já está associado a um volume com dados. Escolha outro nome. O primeiro início cria o esquema automaticamente.

```sh
docker compose -p rotacerta-ensaio up --build -d
docker compose -p rotacerta-ensaio ps
docker compose -p rotacerta-ensaio logs -f coletor
```

Abra [http://localhost:3001](http://localhost:3001). Se a porta estiver ocupada, ajuste `APP_PORT` no `.env` e use o novo endereço. O log `Página 1 confirmada` indica que a primeira página já foi gravada. O painel consulta o banco a cada 15 segundos, e a lista cresce à medida que as páginas são gravadas. No ensaio real, uma carga completa levou aproximadamente quatro horas. Na demonstração, mostre a primeira página, o crescimento da lista e a atualização que a banca provocar, conforme o acesso disponibilizado.

Para testar quando o portal estiver indisponível, use outro nome de projeto e configure `ROTA_FONTE=simulada` e `ROTA_VOLUME=dados`. A simulação confirma 24 entregas no início e 25 ao final, com uma mudança de status. O ensaio simulado valida o Docker, o banco e a interface. A validação com o portal depende do acesso da conta.

#### Pare, retome ou recomece

| Ação | Comando |
|---|---|
| Sair do acompanhamento dos logs | Pressione Ctrl+C. Os serviços iniciados com `-d` continuam rodando. |
| Parar a instalação do ensaio | `docker compose -p rotacerta-ensaio stop` |
| Retomar usando o mesmo banco | `docker compose -p rotacerta-ensaio up -d` |
| Remover contêineres e liberar a porta, preservando os dados | `docker compose -p rotacerta-ensaio down` |
| Ensaiar novamente com zero entregas | Escolha outro nome em `-p` e repita a verificação de contagem. |

**`down -v` remove o volume com os dados.** Para a entrevista, prefira um projeto novo. Mantenha apenas um coletor ativo por conta durante o ensaio.

### Caminho B — Python com ambiente virtual e PostgreSQL local

Os comandos de instalação abaixo são para **Ubuntu 24.04**, que fornece Python 3.12 e PostgreSQL 16.
Em outro sistema, instale Python 3.12 com suporte a `venv`, PostgreSQL 16 com o cliente `psql`
e Git antes de continuar. Se seu terminal padrão for Fish, rode `bash` primeiro para executar estes blocos.

**1. Instale os programas e inicie o banco.**

```sh
sudo apt update
sudo apt install -y git ca-certificates tzdata python3.12 python3.12-venv postgresql-16 postgresql-client-16
sudo systemctl start postgresql
python3.12 --version
psql --version
```

**2. Clone e instale as dependências Python.**

```sh
git clone https://github.com/everton-andrade/rotacerta.git
cd rotacerta/rotacerta-humano
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
python -c "import fastapi, jinja2, psycopg, uvicorn; print('Imports OK')"
python -m unittest -q
```

O arquivo `requirements.txt` instala FastAPI, Jinja2, psycopg com o pacote binário e Uvicorn,
além das dependências transitivas. Para executar também Flake8 e mypy, use os comandos da
seção **Verificações técnicas** no mesmo ambiente virtual.

**3. Crie um usuário local e um banco vazio.**

Escolha uma senha local ao ser solicitado por `createuser`. Execute esse comando uma vez para
criar o usuário `rotacerta_ensaio`. Para um novo ensaio, mantenha esse usuário e escolha um nome
novo de banco em `createdb` e `PGDATABASE`.

```sh
sudo -u postgres createuser --pwprompt rotacerta_ensaio
sudo -u postgres createdb --owner=rotacerta_ensaio rotacerta_ensaio

export PGHOST=127.0.0.1 PGPORT=5432 PGUSER=rotacerta_ensaio PGDATABASE=rotacerta_ensaio
read -rsp 'Senha do PostgreSQL local: ' PGPASSWORD
printf '\n'
export PGPASSWORD PGCONNECT_TIMEOUT=5

psql -v ON_ERROR_STOP=1 -1 -f schema.sql
psql -Atc "SELECT count(*) FROM entregas"
```

A consulta deve retornar **`0`**. Se a criação do banco ou a aplicação do esquema falhar,
corrija o problema antes de iniciar o coletor. Use esse mesmo terminal para manter as variáveis.

**4. Inicie a aplicação e a primeira carga.**

```sh
export ROTA_FONTE=portal ROTA_VOLUME=dados-portal SYNC_INTERVAL=15
read -rp 'Login do portal: ' ROTA_LOGIN
read -rsp 'Senha do portal: ' ROTA_SENHA
printf '\n'
export ROTA_LOGIN ROTA_SENHA

(
  python -m uvicorn web:app --host 127.0.0.1 --port 3001 --limit-concurrency 32 &
  web_pid=$!
  trap 'kill "$web_pid" 2>/dev/null || true' EXIT
  python coletor.py
)
```

Abra [http://localhost:3001](http://localhost:3001) e acompanhe a primeira página nos logs.
Use **Ctrl+C** para parar a aplicação. O PostgreSQL permanece com os dados gravados.
Para testar em modo simulado, crie outro banco, exporte `ROTA_FONTE=simulada` e `ROTA_VOLUME=dados`,
e pule a leitura de login e senha. A execução direta recebe as variáveis do terminal.
O arquivo `.env` usado pelo Compose é lido pelo próprio Compose.

## 2. Roteiro da demonstração

1. Mostre o README e a contagem `0` antes de ligar o coletor.
2. Deixe os logs visíveis ao lado do navegador e mostre a primeira página sendo confirmada.
3. Mostre a lista paginada, filtre por status e busque por código de rastreio, nota fiscal ou destinatário.
4. Abra uma entrega e mostre o status, as datas e as ocorrências em ordem cronológica. Quando houver uma alteração no portal, compare com o painel local pelo mesmo código.
5. Explique como o coletor reconecta, preserva o banco e evita duplicação.
6. Antes da chamada, confirme internet, câmera, microfone e compartilhamento simultâneo do navegador e do terminal.

## 3. Perguntas da entrevista

### Como o sistema foi dividido e por quê?

O Compose sobe três serviços. O **coletor** conversa com o portal, trata a sessão e grava páginas. O **PostgreSQL** mantém uma cópia local, transações e a chave única de rastreio. A **interface** usa FastAPI e templates Jinja para consultar o banco e renderizar busca, filtros e histórico. Isso permite consultar entregas gravadas mesmo durante uma falha do portal. A interface local funciona sem Node.js ou build separado de frontend.

### Como você descobriu o funcionamento do portal?

Durante a navegação da conta, abri **Rede → Fetch/XHR** nas ferramentas de desenvolvedor. Comparei a listagem antes e depois de paginar, abri um detalhe e observei o fluxo de login e renovação. A lista autenticada retorna `itens`, `pagina`, `por_pagina`, `total` e `total_paginas`. O parâmetro `ordenar=-atualizado_em` foi confirmado na requisição e no resultado. A listagem fornece a versão da entrega, e o detalhe fornece o array completo de ocorrências. As observações foram usadas para escrever o adaptador e os testes com respostas fictícias.

### Como funcionam a carga inicial e as atualizações?

A carga inicial percorre todas as páginas por data de criação, incluindo entregues, devolvidas e canceladas. Em cada página, o coletor compara o `atualizado_em` com a versão local e busca detalhes das entregas novas ou alteradas. Isso também permite aproveitar o que já foi salvo quando uma carga inicial é interrompida.

Nos ciclos seguintes, o coletor começa pelas atualizações mais recentes e usa uma janela de sobreposição de dois minutos em relação ao marco anterior. Só avança o marco após concluir o ciclo. Faz ainda uma conferência completa da listagem a cada hora para recuperar mudanças que possam ter passado entre páginas. `SYNC_INTERVAL=15` é a pausa entre ciclos. O tempo da carga inicial depende do volume, da latência e das restrições do portal.

### Como a solução evita duplicatas e mantém o histórico?

O código de rastreio é a chave primária. O PostgreSQL insere ou atualiza a entrega, sem aceitar que uma versão mais antiga substitua a atual. Cada página é gravada em uma transação. Cada detalhe fornece o histórico completo, que é persistido junto com o status original e as datas. O painel mostra os eventos em ordem cronológica.

### O que acontece quando o portal falha, demora, limita ou desconecta?

Cada tentativa HTTP usa timeout de 10 segundos. Erros transitórios e respostas como `429` e `503` podem gerar até duas retentativas, com espera crescente. O cliente respeita o tempo indicado pelo servidor quando há limite. Se a falha persistir, o ciclo termina sem avançar o marco. A interface continua consultando o PostgreSQL, e a próxima tentativa reaproveita o que já foi gravado.

O token é renovado antes de expirar ou após um `401`. O coletor usa o cookie da sessão e repete a consulta uma vez após renovar. Se a renovação for recusada com `401`, tenta um novo login. Se o acesso da conta tiver encerrado, a base local continua disponível e a sincronização depende de o acesso voltar a ser liberado.

### Quais dados são guardados? E se a API passar a devolver novos campos?

O coletor lê a listagem da conta autenticada e consulta detalhes apenas dos códigos que ela retorna. O banco guarda os campos de entrega exigidos, as ocorrências e o progresso da sincronização. O volume real é vinculado a uma impressão do login para evitar misturar contas. Token e cookie ficam em memória, as credenciais são passadas pelo ambiente e os indicadores do portal ficam fora da coleta.

O adaptador seleciona explicitamente os campos usados. Propriedades desconhecidas na lista, no detalhe ou nas ocorrências são ignoradas. Há um teste simulado desse comportamento. Se o portal remover ou mudar um campo obrigatório de forma incompatível, a página falha e o marco é preservado para investigação e nova tentativa.

### O que foi validado e como a IA foi usada?

No ensaio com o portal, confirmei a carga inicial comparando o total com o portal, acompanhei uma entrega passar de aguardando coleta para entregue com cinco ocorrências no painel e testei parar e retomar sem perder os dados. As duas variantes passaram nos 10 testes automatizados. A versão humana também passou no Flake8, na checagem de docstrings, no `mypy --strict` e no limite de complexidade 5.

Usei IA para estruturar o protótipo, implementar o adaptador e escrever testes e documentação. Eu naveguei e conferi as requisições da conta, os dados exibidos e os logs de retomada. Por exemplo, o primeiro exemplo de listagem estava ordenado por criação. Conferi uma nova captura e confirmei que o portal também aceitava ordenação pela atualização, necessária para encontrar mudanças em entregas antigas. Outro exemplo foi a carga de quatro horas medida no ensaio, que corrigiu a expectativa inicial de duração.

### O que ficou de fora e o que faria com mais tempo?

O escopo concentra-se na carga, sincronização e consulta local das entregas. Os indicadores agregados do portal ficam fora da coleta. Com mais tempo, eu mediria a duração de cada etapa da carga inicial para identificar o gargalo, acrescentaria visibilidade do último ciclo bem-sucedido no painel e testaria mudanças incompatíveis de formato com respostas sanitizadas. Manteria a cadência dentro dos limites do portal.

## 4. Verificações técnicas

Na pasta `rotacerta-humano`, use o ambiente virtual criado no caminho B. Se estiver usando o Docker para executar a aplicação, instale Python 3.12 com suporte a `venv` e crie o ambiente antes destas verificações:

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m unittest -v test_portal test_fonte_portal
python -m flake8 *.py .githooks/verificar_segredos.py
python -m mypy --strict *.py .githooks/verificar_segredos.py
```

Para conferir que o arquivo local está ignorado, rode `git check-ignore .env` nessa pasta. Antes de enviar o link, confirme que a branch `main` reúne o código e o README. Os dados reais, dumps e credenciais ficam fora do repositório público. Se as datas recebidas para o desafio já tiverem passado, confirme com a banca a janela de acesso para a demonstração.

A metodologia e a [comparação de tokens](rotacerta-humano/README.md#comparação-de-tokens) ficam no README da variante.
