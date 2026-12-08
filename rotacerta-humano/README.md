# RotaCerta · Painel de entregas

Aplicação local em Python, FastAPI, Jinja e PostgreSQL. A interface mostra as entregas e seu histórico. O coletor pode usar dados fictícios ou sincronizar as entregas da sua conta no portal.

Para começar com todos os pré-requisitos e um banco vazio, siga o [guia de instalação do zero](../README.md#1-instale-e-execute-do-zero).

## Versão

Esta pasta é a **rotacerta-humano**. Rode o Compose dentro dela para manter o volume, os contêineres e o arquivo `.env` independentes da outra versão. A porta configurada no modelo é **3001**. Antes de usar o modo portal, teste uma versão por vez com a sua conta para não duplicar o tráfego de sincronização.

## 1. Prepare o Docker no Linux

1. Se ainda não tiver o Docker, siga a [instalação oficial do Docker Engine](https://docs.docker.com/engine/install/) para sua distribuição. Instale também o plugin Docker Compose conforme as instruções da distribuição.
2. Abra o terminal e confira a instalação:

   ```sh
   docker --version
   docker compose version
   docker info --format '{{.ServerVersion}}'
   ```

3. Se o último comando disser `permission denied` em `/var/run/docker.sock`, tente `sudo docker info --format '{{.ServerVersion}}'`. Se funcionar, você pode prefixar com `sudo` os comandos Docker deste README. Para usar sem `sudo` em uma máquina que você administra, rode `sudo usermod -aG docker "$USER"`, encerre a sessão do Linux e entre novamente. Confirme com `id -nG` e repita o teste. O grupo `docker` concede privilégios equivalentes aos de administrador.
4. Se o erro disser que não consegue conectar ao serviço Docker e você usa Docker Engine com systemd, rode `sudo systemctl start docker` e teste novamente.

O Compose prepara três serviços: `db` (PostgreSQL), `coletor` (sincronização) e `web` (interface). A imagem instala as bibliotecas listadas em `requirements.txt` durante o build. A primeira execução precisa de internet para baixar imagens e dependências.

## 2. Configure o projeto

Abra o terminal na pasta que contém `compose.yaml`. **Só na primeira configuração**, copie o modelo:

```sh
cp .env.example .env
```

Abra o `.env` no seu editor. Preserve esse arquivo ao atualizar o código. Ele guarda suas configurações locais e fica fora do Git.

| Variável | O que colocar |
|---|---|
| `POSTGRES_PASSWORD` | Senha do PostgreSQL local. Escolha antes de criar o volume e mantenha o mesmo valor ao reutilizá-lo. Alterar o arquivo depois não altera a senha gravada no banco. |
| `APP_PORT` | Porta da interface no PC. O arquivo de exemplo usa `3001`. Se estiver ocupada, use uma livre, como `3002`, e abra essa porta no navegador. |
| `SYNC_INTERVAL` | Pausa em segundos **depois que um ciclo do coletor termina ou falha**. O padrão é `15`. |
| `ROTA_FONTE` e `ROTA_VOLUME` | Use `simulada` e `dados` para testar com dados fictícios. Use `portal` e `dados-portal` para a base real. |
| `ROTA_LOGIN` e `ROTA_SENHA` | Preencha com as credenciais do portal no modo real. No modo simulado, podem ficar vazias. |

Para ligar a base real, as linhas correspondentes ficam assim:

```dotenv
ROTA_FONTE=portal
ROTA_VOLUME=dados-portal
ROTA_LOGIN=
ROTA_SENHA=
```

Preencha os dois últimos campos só no arquivo local. A senha do PostgreSQL e a senha do portal são independentes. Para senhas com `$` ou `#`, use aspas simples no valor do `.env` para evitar interpretação pelo Compose.

## 3. Suba e acompanhe

```sh
docker compose --env-file .env up --build -d
docker compose --env-file .env ps
docker compose --env-file .env exec web printenv ROTA_FONTE
docker compose --env-file .env logs -f coletor
```

- `up --build -d` constrói as imagens e deixa os serviços rodando em segundo plano. `ps` mostra o estado dos contêineres.
- O terceiro comando imprime `portal` ou `simulada`. Se devolver `simulada` inesperadamente, confira o `.env` e rode os comandos da pasta que contém a versão atual. Se houver outra instalação ocupando a porta, pare-a na pasta dela ou ajuste `APP_PORT`.
- `logs -f coletor` acompanha a carga. Pressione **Ctrl+C** para sair dessa visualização. Como o Compose foi iniciado com `-d`, os serviços continuam rodando.

Abra [http://localhost:3001](http://localhost:3001). A porta `8000` mostrada no log do Uvicorn é interna ao contêiner. No modo real, o total da tela sobe conforme cada página é confirmada no PostgreSQL. A primeira carga pode demorar dezenas de minutos, dependendo do número de entregas e da resposta do portal. No modo simulado, são 24 entregas na primeira carga, uma nova no ciclo seguinte e uma mudança de status na entrega `RC0000000001` no terceiro ciclo.

### O que o intervalo muda

`SYNC_INTERVAL=15` espera 15 segundos **entre ciclos**. Reduzir esse valor diminui a espera para consultar mudanças depois da carga inicial, mas aumenta a frequência das consultas. A duração de um ciclo também conta. Por exemplo, se ele demora 4 segundos, o próximo começa cerca de 19 segundos após o início do anterior. **Mantenha 15 segundos como ponto de partida.**

A carga inicial percorre as páginas no mesmo ciclo. Ela depende da latência do portal, do número de detalhes necessários e das esperas do cliente para respeitar limites e contornar falhas. Reduzir `SYNC_INTERVAL` não acelera essa carga. A página web também consulta o banco local a cada 15 segundos, em um intervalo independente.

## 4. Pare, retome ou teste com uma base vazia

| O que você quer fazer | Comando |
|---|---|
| Parar e manter os contêineres e os dados | `docker compose stop` |
| Retomar com o mesmo volume | `docker compose up -d` |
| Aplicar mudanças no `.env` ou no código | `docker compose --env-file .env up --build -d` |
| Remover os contêineres e liberar a porta, preservando os dados | `docker compose down` |

O PostgreSQL grava os dados em um **volume Docker**, que fica em disco e sobrevive ao reinício do PC. Use o mesmo nome de projeto e o mesmo `ROTA_VOLUME` para voltar à mesma base. Se parar durante a carga inicial, o coletor volta a percorrer a lista desde a página 1 e reaproveita o que já gravou. Se a carga já terminou, ele retoma a partir do último marco de sincronização. As páginas incompletas são processadas novamente.

**`docker compose down -v` apaga o volume e os dados locais.** Para ensaiar a demonstração do zero sem apagar a base atual, pare os serviços em uso e suba com um nome de projeto novo:

```sh
docker compose stop
docker compose --env-file .env -p rotacerta-demo up --build -d
docker compose --env-file .env -p rotacerta-demo logs -f coletor
```

A primeira execução com esse nome cria outro volume. Continue usando `-p rotacerta-demo` nos comandos que se referem a esse ensaio. Ao terminar, use `docker compose -p rotacerta-demo down` para liberar a porta e `docker compose up -d` para voltar à base anterior. Use um nome novo em cada ensaio que precise de uma base vazia.

## 5. Como a sincronização funciona

A integração foi mapeada pela aba Rede do navegador durante o login, a paginação, a ordenação por última atualização e a abertura de um detalhe. O login envia JSON para `/api/_/auth/sessao`. Cookie e token ficam em memória. O cliente usa `/api/_/auth/renovar` antes do vencimento ou após um `401`. As alterações são lidas em `/api/_/v2/entregas` e o detalhe por código fornece o histórico completo.

A carga inicial percorre as entregas por data de criação, incluindo as finalizadas. Depois, o coletor lista por última atualização e busca detalhes das entregas novas ou alteradas. O marco avança ao terminar o ciclo, com dois minutos de sobreposição. Uma conferência completa por hora ajuda a recuperar itens que mudaram de página durante a leitura. O cliente limita a cadência, respeita `Retry-After` e repete falhas transitórias com espera crescente.

A listagem autenticada delimita as entregas da conta. O coletor consulta detalhes apenas para códigos retornados nessa listagem. O volume real é associado a uma impressão SHA-256 do login para impedir a mistura acidental de contas. A senha, o token e os cookies ficam fora do banco. Ao atualizar um volume antigo, faça o primeiro início com a mesma conta que originou os dados. Para usar outra conta, comece com outro nome de projeto Compose.

O coletor seleciona os campos exigidos pelo manual. Propriedades extras na lista, no detalhe e nas ocorrências passam sem alterar o que é salvo. Se um campo obrigatório desaparecer ou mudar para um formato incompatível, o ciclo falha, mantém as páginas já gravadas e tenta novamente sem avançar o marco.

O código de rastreio é a chave no PostgreSQL. Páginas são gravadas em transações e registros mais antigos não substituem versões recentes. O histórico completo da entrega é atualizado junto com o restante dos dados. A interface consulta o banco local, então continua mostrando as entregas já gravadas se o portal ficar temporariamente indisponível.

### Limites de recursos

A interface publica a porta no próprio PC por padrão (`127.0.0.1`). O Uvicorn limita a concorrência a 32 e pode devolver `503` quando atinge esse limite. O coletor limita as respostas do portal a 4 MiB antes de interpretar o JSON. Uma resposta acima desse limite interrompe o ciclo, preservando as páginas já gravadas. Essas medidas reduzem o consumo de recursos da aplicação local. Defesa contra tráfego distribuído numa publicação pública depende também da infraestrutura na frente da aplicação.

## 6. Testes e demonstração

- Rode `docker compose run --rm --no-deps coletor python -m unittest -v test_portal test_fonte_portal` depois do build para verificar autenticação e sincronização com respostas simuladas.
- Para a demonstração real, suba com um volume novo, mantenha os logs do coletor visíveis e compare o total e algumas entregas com o portal. Confira a busca por código de rastreio, nota fiscal e destinatário, além de filtro, paginação, status e histórico.
- O painel armazena as entregas e ocorrências. Indicadores agregados do portal ficam fora do projeto.

## Checklist antes da demonstração

- [ ] Subir seguindo este README com um projeto Compose novo e conferir a primeira página com a conta real.
- [ ] Mostrar lista, busca, paginação e uma entrega com histórico. No ensaio com dados reais, uma entrega em espera passou a entregue e o painel manteve as cinco ocorrências.
- [ ] Deixar `docker compose logs -f coletor` visível ao lado do navegador.
- [ ] Explicar o que acontece quando o portal falha, demora ou desconecta.
- [ ] Testar internet, câmera, microfone e o compartilhamento simultâneo do navegador e do terminal.
- [ ] Conferir que o repositório contém `.env.example` e que as credenciais estão apenas no `.env` local.

**Explicação para a entrevista.** Cada requisição tem timeout de 10 segundos. Para falhas transitórias de rede e respostas como `429` ou `503`, o cliente espera e repete até duas vezes, respeitando a indicação do portal em caso de limite. Se ainda falhar, registra o erro e tenta no próximo ciclo. Se o token expirar, o coletor tenta renovar e repetir a consulta. A interface continua mostrando os dados do PostgreSQL. O coletor retoma sem descartar páginas confirmadas nem avançar o marco de um ciclo incompleto.

## Proteja as credenciais no Git

O `.gitignore` mantém o `.env`, capturas de rede e pacotes locais fora do Git por padrão. No repositório com as duas variantes, ative o hook pela [raiz](../README.md#4-segurança-e-proteção-de-credenciais). Se esta variante estiver em um repositório próprio, ative o hook na raiz dele com Python 3:

```sh
git config --local core.hooksPath .githooks
```

O hook roda antes do commit e verifica os arquivos preparados no Git, inclusive os que já estavam no índice. Ele identifica arquivos sensíveis, variáveis de credenciais preenchidas, padrões de cookies e tokens e valores reconhecidos no `.env` local. A saída mostra somente o caminho e a regra que disparou. As variáveis vazias e a senha fictícia do PostgreSQL em `.env.example` passam.

Você pode rodar a mesma verificação manualmente depois de `git add`:

```sh
python3 .githooks/verificar_segredos.py
```

Se o `.env` entrou no índice, use `git rm --cached -- .env` para parar de rastreá-lo e manter sua cópia local. Se uma credencial já foi versionada, revogue ou troque a credencial. Remover o arquivo no próximo commit deixa as versões antigas no histórico. O hook precisa ser ativado em cada cópia do projeto e é uma barreira local que pode ser ignorada com `--no-verify`. A checagem depende dos padrões conhecidos e não examina o histórico nem garante a detecção de todos os formatos.

## Verificações de qualidade

Os [testes pelo Docker Compose](../README.md#5-verifique-o-projeto) usam a imagem do coletor. As ferramentas de análise da versão humana estão declaradas em `requirements-dev.txt`.

O Flake8 aplica o limite de complexidade ciclomática 5, até 100 caracteres por linha e docstrings públicas no padrão PEP 257. O mypy verifica também os testes e o verificador de credenciais.

## Comparação de tokens

| Versão | Código de execução | Testes Python | Soma |
|---|---:|---:|---:|
| `rotacerta-ia` | 7.411 | 2.199 | 9.610 |
| `rotacerta-humano` | 10.249 | 2.671 | 12.920 |

A versão compacta usa **2.838 tokens a menos (27,7%) no código de execução**. As duas
pastas oferecem as mesmas funções. A versão humana explicita contratos de dados, tipos,
docstrings e responsabilidades por função. A versão compacta reduz o texto necessário
para colocar o código no contexto de uma IA.

A medição usa `o200k_base` do `tiktoken 0.14.0` e soma os tokens de cada arquivo UTF-8.
A coluna de execução inclui Python da aplicação, SQL, templates, Dockerfile, Compose,
dependências de execução e o hook de Git. Os testes estão em coluna própria.
READMEs, configurações de lint, arquivos de exemplo e caches ficam fora da comparação.
Para reproduzir, instale `tiktoken==0.14.0` e rode `python medir_tokens.py` na pasta que
contém as duas variantes. O número de tokens de um prompt depende do modelo e do conteúdo
que você enviar.
