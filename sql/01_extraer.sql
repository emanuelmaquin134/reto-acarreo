-- Solo lectura. Se ejecuta con psql dentro del servidor del reto:
--   psql -h localhost -U <usuario> -d <base> -f 01_extraer.sql
-- Cada \copy debe ir en una sola línea.

-- 1) Todos los viajes
\copy public.ciclos TO 'ciclos.csv' CSV HEADER

-- 2) Resumen de telemetría por viaje. Sufijo _c = tramo cargado, _v = regreso vacío.
--    Ojo con la clave: ciclos usa CA03 y telemetria usa CA-03.
--    En CA13 y CA23 la cota viene vacía y por eso sus sumas de subida y bajada dan 0.
\copy (SELECT c.ciclo_id, t.* FROM public.ciclos c CROSS JOIN LATERAL (SELECT count(*) FILTER (WHERE cg) AS n_c, avg(caudal) FILTER (WHERE cg) AS caudal_c, avg(velocidad) FILTER (WHERE cg) AS vel_c, max(combustible) FILTER (WHERE cg) - min(combustible) FILTER (WHERE cg) AS comb_c, sum(d) FILTER (WHERE cg) AS dist_c, sum(greatest(dz,0)) FILTER (WHERE cg) AS sube_c, sum(least(dz,0)) FILTER (WHERE cg) AS baja_c, count(*) FILTER (WHERE va) AS n_v, avg(caudal) FILTER (WHERE va) AS caudal_v, avg(velocidad) FILTER (WHERE va) AS vel_v, max(combustible) FILTER (WHERE va) - min(combustible) FILTER (WHERE va) AS comb_v, sum(d) FILTER (WHERE va) AS dist_v, sum(greatest(dz,0)) FILTER (WHERE va) AS sube_v, sum(least(dz,0)) FILTER (WHERE va) AS baja_v FROM (SELECT m.*, m.fecha_hora <= c.llega_descarga AS cg, m.fecha_hora >= c.sale_vacio AS va, sqrt(power(m.x - lag(m.x) OVER w, 2) + power(m.y - lag(m.y) OVER w, 2)) AS d, m.cota - lag(m.cota) OVER w AS dz FROM public.telemetria m WHERE m.camion = concat(left(c.camion,2), chr(45), right(c.camion,2)) AND m.fecha_hora BETWEEN c.sale_cargado AND c.fin WINDOW w AS (ORDER BY m.fecha_hora)) s) t) TO 'viajes.csv' CSV HEADER

-- 3) Telemetría punto a punto del carguío y el viaje cargado de FR01 (la única pala que empieza con F)
\copy (SELECT c.ciclo_id, t.* FROM public.ciclos c CROSS JOIN LATERAL (SELECT m.fecha_hora, round(m.x::numeric,1) AS x, round(m.y::numeric,1) AS y, m.cota, m.velocidad, round(m.caudal::numeric,1) AS caudal FROM public.telemetria m WHERE m.camion = concat(left(c.camion,2), chr(45), right(c.camion,2)) AND m.fecha_hora BETWEEN c.llega_carguio AND c.llega_descarga ORDER BY m.fecha_hora) t WHERE left(c.pala,1) = chr(70)) TO 'fr01.csv' CSV HEADER

-- 4) Posición y velocidad de los 6 camiones en todo el mes. Son 2.3 millones de filas y 58 MB.
--    t = segundos desde el 2026-08-15 00:00.
\copy (SELECT concat(left(camion,2), right(camion,2)) AS camion, extract(epoch FROM fecha_hora - timestamp '2026-08-15')::int AS t, round(x)::int AS x, round(y)::int AS y, round(velocidad)::int AS v FROM public.telemetria ORDER BY 1, 2) TO 'telemetria.csv' CSV HEADER
