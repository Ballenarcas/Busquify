-- Consultas de la demo sobre data/warehouse/busquify.db
-- (DB Browser for SQLite o una extensión de SQLite en VS Code).

-- 1. Resumen de cada carga: ¿cuadra total = correctos + erróneos + duplicados?
SELECT id, fuente, total, correctos, reparados, erroneos, duplicados,
       total = correctos + erroneos + duplicados AS cuadra
FROM cargas
ORDER BY id;

-- 2. Registros RECHAZADOS y por qué (no están en entidades: solo en el informe de la carga).
SELECT c.fuente,
       json_extract(i.value, '$.source_id') AS registro,
       json_extract(i.value, '$.campo')     AS campo,
       json_extract(i.value, '$.mensaje')   AS motivo
FROM cargas c, json_each(c.incidencias) i
WHERE json_extract(i.value, '$.severidad') = 'error'
ORDER BY c.id;

-- 3. Duplicados: no son rechazos, se conserva (o fusiona) uno.
SELECT c.fuente,
       json_extract(i.value, '$.source_id') AS registro,
       json_extract(i.value, '$.mensaje')   AS motivo
FROM cargas c, json_each(c.incidencias) i
WHERE json_extract(i.value, '$.campo') = 'duplicado';

-- 4. Reparaciones y avisos por fuente y campo.
SELECT c.fuente,
       json_extract(i.value, '$.severidad') AS severidad,
       json_extract(i.value, '$.campo')     AS campo,
       count(*)                             AS n
FROM cargas c, json_each(c.incidencias) i
GROUP BY 1, 2, 3
ORDER BY 1, 2, 4 DESC;

-- 5. Lo que sí entró en el almacén.
SELECT fuente, count(*) AS entidades FROM entidades GROUP BY fuente;

-- 6. Entidades con su localidad y provincia (esquema global).
SELECT e.fuente, e.source_id, e.nombre, e.ambito, e.codigo_postal,
       l.nombre AS localidad, p.nombre AS provincia, e.latitud, e.longitud
FROM entidades e
LEFT JOIN localidades l ON l.codigo = e.localidad_codigo
LEFT JOIN provincias  p ON p.codigo = l.provincia_codigo
ORDER BY e.fuente, e.source_id;
