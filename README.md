# El peso al revés

**La columna `toneladas` registra menos peso cuanto más carga lleva el camión.** Pasa en los 6 camiones, en las 9 palas, en los 2 turnos y en los 31 días con datos. El error tapa una subcarga que la guardia puede revisar hoy.

**A la tabla también le faltan viajes.** La telemetría muestra 154 viajes con carga que no están en ella. Son unas 36,000 t.

**[Ver la página interactiva](https://emanuelmaquin134.github.io/reto-acarreo/)** (también se abre con doble clic en `docs/index.html`)

![Página del hallazgo](docs/vista.png)

## Qué encontré

La tabla `ciclos` guarda dos pesos por viaje: `toneladas` y `toneladas_reales`. Deberían subir juntos. Se mueven en sentido contrario (correlación de Spearman de −0.64).

| Carga real del viaje | Promedio en `toneladas` |
|---|---|
| 150 a 170 t | 219.2 t |
| 200 a 210 t | 214.4 t |
| 230 a 240 t | 211.6 t |
| 260 a 275 t | 209.9 t |

`toneladas` no es una medición. Es el resultado de una fórmula donde el peso entra restando:

```
toneladas = 234.954 − 0.1 × peso
```

Dos huellas lo muestran:

- **Todos los valores terminan igual.** Los 8,697 tienen un 4 en el tercer decimal. En una balanza ese dígito sería cero o cambiaría de un viaje a otro. Un 4 fijo delata una constante.
- **Solo una constante calza.** Probé 1,201 valores entre 229 y 241. Con 234.954 el peso despejado coincide hasta el decimal con `toneladas_reales` en el 13.9% de los viajes. La segunda mejor llega al 0.6%.

En la mitad de los viajes la diferencia es de 4.4 t o menos. Mi lectura es que la fórmula usa otra toma del mismo peso. Es razonable porque la balanza a bordo da un primer dato bajo la pala y otro más preciso cuando el camión ya avanzó por la vía ([Coal Age](https://www.coalage.com/departments/product-news/onboard-weighing-system-delivers-instant-accurate-data/)).

## Por qué importa

No sé cuál de las dos columnas usa la operación en sus reportes. Si usa `toneladas`:

- **La producción del mes sale distinta.** Las dos columnas difieren en 195,804 t (10.7%).
- **La conciliación con planta no cuadra.** De esa diferencia 36,491 t fueron a las chancadoras.
- **La pala que menos carga parece la mejor.** FR01 figura primera con 215.2 t por viaje. En carga real es la última con 200.1 t. Las demás promedian 237.1 t.
- **Los viajes más pesados se esconden.** El 5% con menor `toneladas` llevaba en promedio 248.6 t reales.

El error no salta a la vista porque el promedio parece normal. `toneladas` varía 1.7 t entre viajes cuando la carga real varía 14.6 t.

Que el despacho no refleje la carga real ya pasó en otras minas. Komatsu cuenta [un caso](https://www.komatsu.com/en-us/case-studies/komatsu-helps-african-coal-mine-increase-loading-efficiency) donde la producción reportada no coincidía con la topografía y los camiones iban 13% por debajo de su carga.

### La subcarga que el error tapa

FR01 carga el ripio de dos formas. De sus 494 viajes 178 salieron livianos con 163 t en promedio. Los otros 316 salieron llenos con 220 t. En las otras ocho palas solo 6 de 8,172 viajes bajaron de 190 t.

| Viajes de FR01 con ripio | Viajes | Livianos (menos de 190 t) |
|---|---|---|
| A botaderos de cota 745 o más | 159 | 77% |
| A botaderos más bajos | 335 | 17% |

- **Va por tandas.** Una tanda son los viajes seguidos de un camión al mismo botadero. De 62 tandas de tres viajes o más 53 fueron casi todas de un solo tipo. Por azar saldrían 37.
- **Cambia dentro del mismo día.** El 10 de septiembre CA13 hizo 8 viajes a un botadero bajo con 214 t. Siguió con 13 a uno alto con 165 t. Terminó con 5 a uno bajo con 211 t. La pala y el frente eran los mismos.
- **`toneladas` los premia.** Los 178 viajes livianos aparecen en el 10% más cargado. Todos.
- **Tiene un costo.** Con la carga llena el mismo ripio se movía con 46 viajes menos en el mes.

### Por qué FR01 carga liviano

Puse a prueba cuatro explicaciones:

| Explicación | Qué dicen los datos | Resultado |
|---|---|---|
| Falla la balanza | En 41 casos el mismo camión trabajó el mismo día con otras palas y marcó 237 t en promedio. Las dos tomas de peso coinciden en 175 de los 178 livianos | Descartada |
| El ripio sale de otra zona | En el día típico hay 7 m entre el sitio donde cargaron los livianos y el de los llenos. Dentro de cada grupo la variación normal es de 10 m | Descartada |
| Se da un pase menos para ir más rápido | En la parada de carguío los livianos estuvieron 8.7 min y los llenos 7.2 min (medianas) | Sin respaldo |
| Se carga según el destino | En 15 casos FR01 cargó hacia los dos tipos de botadero en la misma hora. Hacia el alto salió más liviano en 13 y llevó 23 t menos en promedio. Con las otras palas no ocurre: en 124 casos llevó 2 t más | La más probable |

Los datos apuntan a una decisión o una costumbre ligada al botadero y no a una falla. No es una regla fija: de 20 tandas a botaderos altos 15 fueron livianas y 3 llenas. De 42 a los bajos 4 fueron livianas. La pregunta para la guardia es concreta: si hay una orden de cargar menos hacia los botaderos altos. Si existe debe estar escrita con su límite. Si no existe el mismo ripio se puede mover con menos viajes.

## También faltan viajes

En `ciclos` el `fin` de un viaje es la `llega_carguio` del siguiente. Esa cadena se rompe 86 veces en el mes. Con la telemetría reconstruí lo que pasó en esos cortes:

| Qué falta | Viajes reconstruidos | Toneladas estimadas |
|---|---|---|
| La noche del 4 al 5 de septiembre | 87 | 20,600 |
| El último viaje antes de una parada larga | 67 | 15,800 |

- **La noche completa.** Entre las 17:30 y las 06:56 la tabla no tiene ningún viaje de los 6 camiones. En esas 13 horas la flota recorrió 675 km. El mes tiene otras 6 horas sin viajes y en ellas recorrió 26 km. Esas sí fueron paradas.
- **El último viaje.** Ningún ciclo anotado pasa de 120 minutos y ningún corte dura menos. El ciclo más largo tiene 119.98 y el corte más corto 120.26. Todo indica que una regla elimina los ciclos de más de dos horas. El camión que descarga y luego se detiene cae en ella y su carga desaparece del mes.
- **Es probable que se puedan recuperar.** Los números de ciclo avanzaron 1,656 esa noche. Lo usual en ese horario son unos 900. Los viajes pueden seguir en el sistema de origen.

Un reporte hecho con esta tabla marca cero toneladas esa noche y pierde una carga en cada parada larga. En total falta el 1.8% de las toneladas del mes. De los 154 viajes 21 fueron a las chancadoras.

## Cómo lo verifiqué

**1. No depende de un equipo ni de un día.** La relación es negativa en cada camión, cada pala, cada turno y cada día por separado.

**2. La telemetría es una fuente independiente.** Comparé viajes del mismo camión con el mismo frente y la misma descarga. Controlé la distancia y el desnivel. Este es el cambio por cada 10 t más de `toneladas_reales`:

| Tramo | Combustible | Velocidad |
|---|---|---|
| Cargado | **+1.8%** (1.2 a 2.3) | **−1.4%** (−1.8 a −1.0) |
| Regreso vacío | −0.3% (−0.9 a 0.2) | −0.2% (−0.8 a 0.3) |

Entre paréntesis va el intervalo de 95%. El regreso vacío es el control: la carga ya no está y el efecto desaparece. También barajé las cargas 2,000 veces dentro de cada ruta. El azar nunca igualó el efecto del tramo cargado.

**3. El peso escondido en `toneladas` también se comporta como peso.** Con 10 t más del peso despejado el camión cargado gasta 1.0% más (0.5 a 1.5). La información está en la columna con el signo cambiado.

**4. El resultado no depende de cómo lo calculé.** Repetí la prueba de 18 formas: otros filtros, el mismo día, el mismo operador, sin FR01 y sacando un camión por vez. En el tramo cargado la dirección se mantuvo en todas. El intervalo no toca el cero en 16 de 18 para combustible y en 17 de 18 para velocidad. En el regreso vacío lo toca siempre.

Las excepciones son dos. Los viajes de FR01 por sí solos son pocos para concluir. Y el resultado de combustible necesita quitar los saltos del contador, que en un viaje llegó a marcar más de 2 millones de galones. El de velocidad no depende de ese filtro.

**5. La reconstrucción se midió con viajes conocidos.** Cuento un viaje cuando el camión se detiene donde otros cargaron y después donde otros descargaron. Entre las dos paradas debe recorrer 500 m o más. No miro el registro del propio camión. Con esa regla aparecen 6,382 de los 6,996 viajes anotados que tienen telemetría completa (91%). En todo el mes marca 10 que no están en la tabla ni en un corte. Cambié los parámetros de 11 formas y el total de viajes que faltan quedó entre 144 y 158.

Los 154 viajes se comportan como viajes cargados. Recorrieron la distancia usual entre su pala y su destino (101%). Fueron a la velocidad de un camión cargado en esa ruta y al 77% de la de uno vacío.

Fuera de esa noche hay 51 cortes con telemetría y en 45 el camión completó un viaje antes de parar. Es lo que se espera de una regla que recupera el 91%. Por eso creo que hay un viaje perdido en cada corte.

El detalle por camión y por variante está en `resultados/`.

## Qué descarté

- **Que los viajes con peso casi cero fueran camiones vacíos.** En los 19 que se pueden comparar el camión fue al 97% de la velocidad y gastó al 94% del caudal usual de un viaje cargado en su ruta. Lo más probable es una falla del pesaje.
- **Que fuera culpa de un camión, una pala o un turno.** El patrón está en todos.
- **Que los viajes livianos de FR01 fueran una falla de la balanza, otra zona del frente o un carguío más corto.** El detalle está en la tabla de arriba. El recorrido tampoco influye: con las otras palas la carga media queda entre 236 y 240 t a cualquier distancia.
- **Que `combustible` fuera el nivel del tanque.** Se comporta como un contador acumulado. En los seis camiones su avance por hora queda a menos de 7% del `caudal` medido.
- **Usar la altura de CA13 y CA23.** Viene vacía.
- **Otras pistas que no llevaron a nada.** Ningún operador pasa de 12.4 horas seguidas. Los 810 viajes que salen de un stock de óxidos o de sulfuros fueron a un destino del mismo mineral. Hay 426 regresos largos sin cambio de operador. En 343 pude ubicar la parada y 250 fueron en los mismos 7 lugares. Parece abastecimiento o refrigerio.

## Qué construí para actuar

| Pieza | Para quién | Qué hace |
|---|---|---|
| `sql/02_vistas.sql` | Sistemas y reportes | Crea `viajes_peso_confiable` con un solo peso por viaje y `viajes_por_revisar` con los pendientes. También señala dónde se corta el registro. No toca las tablas originales |
| `src/alerta.py` | Jefe de guardia, instrumentación y sistemas | Hace la misma revisión por día. Dice dónde se concentra la subcarga y qué camiones dejaron de registrar. Avisa mientras la columna siga invertida |
| `src/registro.py` | Sistemas | Arma la lista de los 154 viajes por recuperar con camión, horas, pala, destino y toneladas estimadas. La lista queda en `salida/` y no se publica |
| `docs/index.html` | Superintendencia | Explica el hallazgo y asigna responsables |

Dos ejemplos. El 28 de agosto la alerta marca 17 viajes con subcarga y 16 fueron al mismo botadero con 167 t de media. El 4 de septiembre avisa que el registro se cortó en los 6 camiones.

En el mes marca 185 viajes con subcarga (179 de FR01), 86 cortes del registro, 66 viajes sin lectura de peso y 30 donde `toneladas` quedó en su máximo porque la fórmula recibió un peso de cero. De los 66 sin lectura la vista recupera 37 con el peso despejado. Ese peso queda a 10 t o menos del real en el 77% de los viajes.

El umbral de subcarga es de 190 t. Ahí se separan los dos grupos de FR01 y equivale al 80% de la carga mediana. La operación debe ajustarlo.

## Límites

- No sé de qué sistema sale cada columna. Lo deduje de los datos. También cabe que la inversión haya aparecido al preparar los datos del reto. Lo mismo vale para los viajes que faltan.
- Las toneladas de los viajes que faltan son una estimación con la carga media de cada pala. Esa noche CA03, CA04 y CA23 tuvieron poca telemetría y por eso el número real debe ser mayor.
- La telemetría indica qué columna sigue a la carga. No demuestra que `toneladas_reales` sea exacta. Para fijar la cifra oficial hace falta una balanza.
- El ripio puede pesar menos por volumen. Eso explicaría que los viajes llenos de FR01 queden en 220 t y no en 237 t. No explica que haya dos grupos.
- No puedo confirmar que exista una orden de cargar menos. También cabe que el ripio de los botaderos altos sea distinto aunque salga del mismo sitio. Hay que preguntarlo y verlo en campo. La prueba del sitio y del tiempo usa los 352 viajes de FR01 con telemetría del carguío. Ese tiempo puede incluir espera.
- La telemetría tiene huecos que conviene atender. CA03 no tiene registros en el 44% de sus viajes. CA04 marca caudal cero en el 58%. CA13 y CA23 no registran la altura. El contador de combustible de CA13 y CA23 da saltos.
- Una de las pruebas con el regreso vacío dio distinto de cero: la velocidad con el peso despejado (+0.5%). Puede ser azar. Está en `resultados/prueba_telemetria.csv`.

## Cómo reproducirlo

```bash
pip install -r requirements.txt
# 1. Ejecutar sql/01_extraer.sql en el servidor y copiar los cuatro CSV a datos/
python src/analisis.py                                   # todas las cifras
python src/pagina.py                                     # genera la página
python src/alerta.py datos/ciclos.csv --dia 2026-08-28   # alerta de un día
python -m unittest discover tests                        # pruebas sin datos reales
python src/registro.py                                   # lista de viajes por recuperar
```

El repositorio es público. Por eso no incluye los datos crudos, los nombres de operadores, el nombre de la mina ni las credenciales. Solo hay resultados agregados. Las unidades de `caudal` (gal/h) y `combustible` (gal) las confirmó GUNJOP.
