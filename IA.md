# Uso de IA

Usé Claude durante todo el reto.

- **Lo que hice yo.** Me conecté al servidor y ejecuté las consultas. Abrí los archivos y avisé cuando venían mal. Pregunté a GUNJOP por las unidades y por el manejo del repositorio. Pedí una revisión completa antes de entregar. Elegí profundizar en las dos formas de cargar de FR01 y traje la telemetría del carguío para buscar la causa. Cuando el trabajo parecía listo insistí en revisar la base completa y extraje los 2.26 millones de registros. De ahí salieron los viajes que faltan.
- **Lo que hizo la IA.** Propuso las hipótesis. Escribió las consultas, el código, la página y el borrador de estos documentos.

## Qué me dio la IA

- Los comandos para conectarme y las consultas SQL.
- La revisión inicial de los datos, donde apareció la relación inversa entre los dos pesos.
- La prueba con telemetría y la idea de usar el regreso vacío como control.
- La regla para reconstruir viajes con las paradas de los camiones.
- La alerta, las vistas SQL, las pruebas y la página.

## Qué se corrigió

| Lo que dijo o hizo la IA | Cómo se detectó | Corrección |
|---|---|---|
| Dio el análisis por terminado con la tabla de viajes, un resumen de la telemetría y los puntos de una sola pala | Le dije que había miles de datos que no estaba viendo | Se revisó la telemetría completa y aparecieron 154 viajes sin anotar |
| Cruzó las tablas suponiendo que el camión se escribe igual en ambas | Abrí los archivos y venían vacíos: 0 coincidencias en 8,747 viajes | En `ciclos` es `CA03` y en `telemetria` es `CA-03`. Se cambió la clave y la consulta se probó en una base simulada |
| Interpretó `combustible` como el nivel del tanque | En la primera muestra los valores subían de a poco | Es un contador acumulado y el consumo sale por diferencia. GUNJOP confirmó las unidades |
| Presentó los viajes con carga casi cero como el caso más extremo del error | La telemetría mostró la velocidad de un viaje cargado | No iban vacíos. Se tratan como falla del pesaje |
| Presentó el 10.7% como producción faltante | Ninguna prueba confirma el valor absoluto | Se reporta como diferencia entre columnas. Falta una balanza |
| Trató cada viaje como independiente en la primera prueba estadística | Los viajes de un mismo día se parecen y eso exagera la certeza | Los errores se agrupan por camión y día. Menos camiones quedaron concluyentes por separado y el resultado conjunto se mantuvo |
| No avisó que el resultado de combustible necesita quitar los saltos del contador | Salió en la revisión final | El README lo declara y hay una tabla con 18 variantes del cálculo |
| Dejó la subcarga de FR01 como una duda entre material y llenado | Salió en la revisión final | Se estudió viaje por viaje. FR01 trabaja por tandas livianas o llenas y la balanza está bien |
| Dijo que el 86% de los viajes a botaderos altos iba liviano | Ese número salía de un modelo estadístico y no de contar viajes | Contando los viajes bajo 190 t son el 77% |
| Propuso que los viajes livianos eran un pase de cucharón menos | Se comparó con la telemetría del carguío | Los livianos no demoraron menos. Los datos apuntan a que se carga según el destino |
| Dio dos datos equivocados de los sensores: CA03 sin telemetría en el 51% de sus viajes y altura fija en CA13 y CA23 | Salió en la revisión final y en los datos punto a punto | El 51% era solo del tramo cargado. Sin ningún registro está el 44%. La altura viene vacía |
| Para reconstruir viajes usó también los anotados del mismo camión. Además contó maniobras cortas como viajes | Salió al revisar la lista viaje por viaje | La regla mira solo a los otros camiones y exige 500 m de recorrido. Se midió contra 6,996 viajes anotados. El total bajó de 161 a 154 |
| Me dio una consulta que parecía colgada | Avisé que no respondía | La reescribió. En la base de prueba dio lo mismo en 2 segundos en vez de 27 |
| El código usaba una librería que no estaba declarada | Falló al probarlo en un entorno limpio | Se quitó esa dependencia y se probó con dos versiones de pandas |

Todas las cifras se vuelven a generar con `src/analisis.py`. La sensibilidad de la reconstrucción sale de `src/registro.py --sensibilidad`.
