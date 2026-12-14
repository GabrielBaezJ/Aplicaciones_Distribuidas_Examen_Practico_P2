CREATE TABLE usuarios (
  id SERIAL PRIMARY KEY,
  nombre TEXT UNIQUE NOT NULL,
  clave_hash TEXT NOT NULL,
  saldo NUMERIC(12,2) NOT NULL CHECK (saldo >= 0)   -- Consistencia
);
CREATE TABLE transferencias (
  id SERIAL PRIMARY KEY,
  origen INT NOT NULL REFERENCES usuarios(id),
  destino INT NOT NULL REFERENCES usuarios(id),
  monto NUMERIC(12,2) NOT NULL CHECK (monto > 0),
  comision NUMERIC(12,2) NOT NULL CHECK (comision >= 0),
  creada TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (origen <> destino)
);
