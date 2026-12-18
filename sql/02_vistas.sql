-- Dos vistas para la operación. No modifican las tablas originales.
-- Se crean en el esquema del usuario que ejecuta el archivo:
--   psql -h localhost -U <usuario> -d <base> -f 02_vistas.sql

-- 1) Un solo peso por viaje, con la fuente de donde salió.
--    sin_registro_h: horas hasta el siguiente viaje del mismo camión. Normalmente es 0 porque el
--    `fin` de un viaje es la `llega_carguio` del siguiente. Si es mayor falta al menos un viaje.
CREATE OR REPLACE VIEW viajes_peso_confiable AS
SELECT b.*,
       CASE WHEN toneladas_reales >= 50 THEN toneladas_reales
            WHEN peso_despejado BETWEEN 100 AND 300 THEN peso_despejado
       END AS peso_confiable,
       CASE WHEN toneladas_reales >= 50 THEN 'toneladas_reales'
            WHEN peso_despejado BETWEEN 100 AND 300 THEN 'despejado de toneladas'
            ELSE 'sin peso'
       END AS fuente_peso
FROM (
  SELECT ciclo_id, llega_carguio, fin, turno, camion, pala, descarga,
         toneladas, toneladas_reales,
         round(((234.954 - toneladas) * 10)::numeric, 1)::float8 AS peso_despejado,
         (extract(epoch FROM lead(llega_carguio) OVER (PARTITION BY camion ORDER BY llega_carguio) - fin) / 3600)::float8 AS sin_registro_h
  FROM public.ciclos
) b;

-- 2) Viajes que alguien debe revisar. Mismas reglas que src/alerta.py.
CREATE OR REPLACE VIEW viajes_por_revisar AS
SELECT v.*, r.alerta
FROM viajes_peso_confiable v
CROSS JOIN LATERAL (VALUES
  ('SUBCARGA',            toneladas_reales >= 50 AND toneladas_reales < 190),
  ('SIN_PESO',            toneladas_reales IS NULL OR toneladas_reales < 50),
  ('TONELADAS_EN_MAXIMO', abs(toneladas - 234.954) < 0.005),
  ('FALTA_UN_VIAJE',      sin_registro_h > 0)
) AS r(alerta, aplica)
WHERE r.aplica;

-- Producción por día con la columna actual y con el peso confiable:
--   SELECT llega_carguio::date AS dia, sum(toneladas), sum(peso_confiable)
--   FROM viajes_peso_confiable GROUP BY 1 ORDER BY 1;
-- Pendientes de una guardia:
--   SELECT * FROM viajes_por_revisar
--   WHERE llega_carguio::date = '2026-08-30' AND turno = 'A' ORDER BY llega_carguio;
-- Comprobar la noche sin viajes. La primera consulta da 0 y la segunda muestra a los camiones en movimiento:
--   SELECT count(*) FROM public.ciclos
--   WHERE sale_cargado BETWEEN '2026-09-04 18:00' AND '2026-09-05 06:30';
--   SELECT camion, count(*) FILTER (WHERE velocidad > 5) AS registros_en_movimiento FROM public.telemetria
--   WHERE fecha_hora BETWEEN '2026-09-04 18:00' AND '2026-09-05 06:30' GROUP BY camion ORDER BY camion;
