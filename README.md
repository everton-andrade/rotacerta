# RotaCerta · Guia para a entrevista

Aplicação local que sincroniza as entregas da conta autenticada da RotaCerta e permite consultar o status e o histórico pelo navegador. A [versão humana](rotacerta-humano/README.md) usa tipagem explícita, docstrings e verificações de qualidade. A [versão compacta](rotacerta-ia/README.md) oferece as mesmas funções com menos tokens. O roteiro abaixo usa a versão humana.

## 1. Execute do zero no notebook

**Pré-requisitos:** Git, Docker Engine ou Docker Desktop em execução, Docker Compose v2, internet para baixar as imagens e acesso ao portal para testar com dados reais. O Docker instala as dependências Python durante o build. No Linux, confira se o terminal tem acesso ao Docker:

```sh
git --version
docker compose version
docker info --format '{{.ServerVersion}}'
```

Se o último comando retornar erro de permissão no socket, no terminal do sistema tente `sudo docker info --format '{{.ServerVersion}}'`. Se funcionar, use `sudo` nos comandos Docker abaixo. Se o terminal integrado bloquear `sudo` por `no new privileges`, use o terminal do sistema para o Compose e deixe o código aberto no editor.

### Configure a conta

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

### Comprove que o banco começa vazio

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

Abra [http://localhost:3001](http://localhost:3001). Se a porta estiver ocupada, ajuste `APP_PORT` no `.env` e use o novo endereço. O log `Página 1 confirmada` indica que a primeira página já foi gravada. O painel consulta o banco a cada 15 segundos, e a lista cresce à medida que as páginas são gravadas. No PC, uma carga real completa levou aproximadamente quatro horas. Na demonstração, mostre a primeira página, o crescimento da lista e a atualização que a banca provocar, conforme o acesso disponibilizado.

Para testar quando o portal estiver indisponível, use outro nome de projeto e configure `ROTA_FONTE=simulada` e `ROTA_VOLUME=dados`. A simulação confirma 24 entregas no início e 25 ao final, com uma mudança de status. O ensaio simulado valida o Docker, o banco e a interface. A validação com o portal depende do acesso da conta.

### Pare, retome ou recomece

| Ação | Comando |
|---|---|
| Sair do acompanhamento dos logs | Pressione Ctrl+C. Os serviços iniciados com `-d` continuam rodando. |
| Parar a instalação do ensaio | `docker compose -p rotacerta-ensaio stop` |
| Retomar usando o mesmo banco | `docker compose -p rotacerta-ensaio up -d` |
| Remover contêineres e liberar a porta, preservando os dados | `docker compose -p rotacerta-ensaio down` |
| Ensaiar novamente com zero entregas | Escolha outro nome em `-p` e repita a verificação de contagem. |

**`down -v` remove o volume com os dados.** Para a entrevista, prefira um projeto novo. Se já houver uma instalação sincronizando com a mesma conta em outra máquina, pare o coletor dela durante o novo ensaio.

## 2. Roteiro da demonstração

1. Mostre o README e a contagem `0` antes de ligar o coletor.
2. Deixe os logs visíveis ao lado do navegador e mostre a primeira página sendo confirmada.
3. Mostre a lista paginada, filtre por status e busque por código de rastreio, nota fiscal ou destinatário.
4. Abra uma entrega e mostre o status, as datas e as ocorrências em ordem cronológica. Quando houver uma alteração no portal, compare com o painel local pelo mesmo código.
5. Explique como o coletor reconecta, preserva o banco e evita duplicação. Se precisar mostrar uma base cheia enquanto o ensaio inicia, identifique a instalação de reserva separadamente.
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

No PC, confirmei a carga inicial comparando o total com o portal, acompanhei uma entrega passar de aguardando coleta para entregue com cinco ocorrências no painel e testei parar e retomar sem perder os dados. As duas variantes passaram nos 10 testes automatizados. A versão humana também passou no Flake8, na checagem de docstrings, no `mypy --strict` e no limite de complexidade 5. O ensaio no notebook deve confirmar o procedimento com volume vazio nessa máquina.

Usei IA para estruturar o protótipo, implementar o adaptador e escrever testes e documentação. Eu naveguei e conferi as requisições da conta, os dados exibidos e os logs de retomada. Por exemplo, o primeiro exemplo de listagem estava ordenado por criação. Conferi uma nova captura e confirmei que o portal também aceitava ordenação pela atualização, necessária para encontrar mudanças em entregas antigas. Outro exemplo foi a carga de quatro horas medida no PC, que corrigiu a expectativa inicial de duração.

### O que ficou de fora e o que faria com mais tempo?

O escopo concentra-se na carga, sincronização e consulta local das entregas. Os indicadores agregados do portal ficam fora da coleta. Com mais tempo, eu mediria a duração de cada etapa da carga inicial para identificar o gargalo, acrescentaria visibilidade do último ciclo bem-sucedido no painel e testaria mudanças incompatíveis de formato com respostas sanitizadas. Manteria a cadência dentro dos limites do portal.

## 4. Verificações técnicas

Na pasta `rotacerta-humano`, com Python 3.12 em um ambiente virtual:

```sh
python -m pip install -r requirements-dev.txt
python -m unittest -v test_portal test_fonte_portal
python -m flake8 *.py .githooks/verificar_segredos.py
python -m mypy --strict *.py .githooks/verificar_segredos.py
```

Para conferir que o arquivo local está ignorado, rode `git check-ignore .env` nessa pasta. Antes de enviar o link, confirme que a branch `main` reúne o código e o README. Os dados reais, dumps e credenciais ficam fora do repositório público. Se as datas recebidas para o desafio já tiverem passado, confirme com a banca a janela de acesso para a demonstração.

A metodologia e a [comparação de tokens](rotacerta-humano/README.md#comparação-de-tokens) ficam no README da variante.

## Levar a base para outro computador

Use a pasta cuja base real está atualizada. No PC de origem, com o PostgreSQL rodando:

```sh
sudo docker compose stop coletor
sudo docker compose exec -T db pg_dump -U rotacerta -d rotacerta -Fc > ../rotacerta.dump
sudo docker compose exec -T db pg_restore --list < ../rotacerta.dump
```

Copie o dump por um meio privado e leve o código ao notebook. Configure o `.env` local da versão escolhida para `ROTA_FONTE=portal` e `ROTA_VOLUME=dados-portal`, usando a mesma conta do portal. Em um **projeto novo de destino**, execute na pasta dessa versão, com o dump na pasta pai:

```sh
sudo docker compose -p rotacerta-notebook up -d --wait db
sudo docker compose -p rotacerta-notebook exec -T db pg_restore \
  -U rotacerta -d rotacerta --clean --if-exists --no-owner --no-privileges \
  --single-transaction < ../rotacerta.dump
sudo docker compose -p rotacerta-notebook up --build -d
```

O dump restaura as entregas e o marco de sincronização. O coletor consulta as mudanças e pode fazer uma conferência completa da listagem conforme o horário da última conferência gravada. O detalhe completo é requisitado apenas para registros ausentes ou mais recentes. Use sempre `-p rotacerta-notebook` ao gerenciar essa instalação. O comando de restauração substitui objetos no banco de destino e foi escrito para o volume novo.

Se seu Docker funciona sem sudo, remova o prefixo dos comandos. O dump contém dados da empresa. Mantenha-o fora do Git e transfira-o por um meio privado. Para demonstrar uma carga do zero, use outro nome de projeto Compose, mantendo o volume restaurado como reserva.
