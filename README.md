# RotaCerta

Painel local para sincronizar e consultar entregas da RotaCerta. O projeto tem duas variantes funcionais:

- [Versão compacta](rotacerta-ia/README.md), porta 3000.
- [Versão com tipagem e verificações estritas](rotacerta-humano/README.md), porta 3001.

As duas usam o mesmo Docker Engine quando iniciadas na mesma máquina, com projetos e volumes PostgreSQL independentes. Execute uma versão por vez em modo portal para evitar trabalho duplicado. Veja a comparação de tokens nos READMEs das variantes.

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
