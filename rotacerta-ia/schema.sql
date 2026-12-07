CREATE TABLE entregas (
    codigo text PRIMARY KEY,
    nota_fiscal text NOT NULL,
    pedido text NOT NULL,
    destinatario text NOT NULL,
    destino text NOT NULL,
    origem text NOT NULL,
    peso numeric NOT NULL,
    volumes integer NOT NULL,
    mercadoria numeric NOT NULL,
    frete numeric NOT NULL,
    status text NOT NULL,
    previsao date,
    entregue_em timestamptz,
    registrada_em timestamptz NOT NULL,
    atualizada_em timestamptz NOT NULL,
    ocorrencias jsonb NOT NULL
);

CREATE INDEX entregas_status_codigo ON entregas (status, codigo);

CREATE TABLE sincronizacao (
    fonte text PRIMARY KEY,
    cursor integer NOT NULL
);

INSERT INTO sincronizacao VALUES ('simulada', 0);

CREATE TABLE progresso_portal (
    marco timestamptz,
    ultima_carga timestamptz,
    conta text
);

INSERT INTO progresso_portal DEFAULT VALUES;
