# Dashboard de Incidencia Delictiva
### SESNSP · RNID 2026 · Python + FastAPI

---

## Requisitos
- Python 3.10 o superior
- pip

---

## Instalación

```bash
# 1. Entra al directorio del proyecto
cd dashboard-incidencia

# 2. (Opcional pero recomendado) Crea un entorno virtual
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # Linux/Mac

# 3. Instala dependencias
pip install -r requirements.txt
```

---

## Agregar datos

Copia todos los archivos ZIP de SESNSP/RNID directamente dentro de la carpeta `data/`:

```
dashboard-incidencia/
└── data/
    ├── Estatal-Delitos-2015-2025_mar2026.zip
    ├── Estatal-Víctimas-2015-2025_mar2026.zip
    ├── Municipal-Delitos-2015-2025_mar2026.zip
    ├── RNID-Delitos_Estatal-2026-mar2026.zip
    ├── RNID-Delitos_Municipal-2026-mar2026.zip
    ├── RNID-Víctimas_Estatal-2026-mar2026.zip
    └── RNID-Víctimas_Municipal-2026-mar2026.zip
```

El sistema detecta automáticamente:
- **Formato legacy** (2015-2025): columnas anchas con Enero…Diciembre
- **Formato RNID 2026**: formato largo

---

## Ejecutar

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

Abre en el navegador: **http://localhost:8000**

---

## Actualizar datos (sin reiniciar)

Cuando llegue una nueva descarga mensual:
1. Copia los nuevos ZIPs en la carpeta `data/`
2. Haz clic en el botón **🔄 Recargar datos** en el header del dashboard
3. Los datos se recargan en caliente sin necesidad de reiniciar el servidor

---

## Funcionalidades

### Pestaña Delitos
- Serie de tiempo mensual (filtrable por estado, municipio, tipo, rango de años)
- Top 15 tipos de delito
- Comparativo top 20 estados por año
- Mapa de calor mensual (año × mes)
- Top 10 municipios por año
- Tendencia anual top 5 tipos de delito

### Pestaña Víctimas
- Serie de tiempo mensual de víctimas
- Víctimas por sexo (doughnut)
- Top tipos de delito en víctimas

### Pestaña Tabla
- Tabla paginada con todos los registros filtrados
- Exportar a **CSV**
- Exportar a **Excel (.xlsx)**

### Filtros disponibles
- Estado / Entidad federativa
- Municipio (se actualiza según el estado seleccionado)
- Tipo de delito
- Rango de años (inicio/fin)
- Año comparativo (para gráficas de comparación)

---

## Estructura del proyecto

```
dashboard-incidencia/
├── main.py              ← Backend FastAPI
├── requirements.txt     ← Dependencias Python
├── data/                ← ZIPs de SESNSP/RNID (tú los pones aquí)
├── static/
│   └── index.html       ← Frontend completo (HTML + CSS + JS)
└── README.md
```

---

## API REST disponible

| Endpoint | Descripción |
|---|---|
| `GET /api/status` | Estado general, archivos y conteos |
| `GET /api/reload` | Recarga ZIPs sin reiniciar |
| `GET /api/estados` | Lista de entidades federativas |
| `GET /api/municipios` | Lista de municipios (filtrable por estado) |
| `GET /api/tipos_delito` | Catálogo de tipos de delito |
| `GET /api/anios` | Años disponibles en los datos |
| `GET /api/resumen` | KPIs: total, top5, tendencia, mes pico |
| `GET /api/serie_tiempo` | Serie mensual para gráfica de línea |
| `GET /api/por_tipo` | Agrupado por tipo de delito |
| `GET /api/comparativo_estados` | Ranking por entidad federativa |
| `GET /api/mapa_calor` | Matriz año × mes |
| `GET /api/top_municipios` | Ranking de municipios |
| `GET /api/victimas_sexo` | Desglose por sexo |
| `GET /api/tendencia_anual_tipo` | Líneas de top 5 tipos por año |
| `GET /api/tabla` | Tabla paginada (page, per_page) |
| `GET /api/exportar_csv` | Descarga CSV con filtros aplicados |
| `GET /api/exportar_excel` | Descarga Excel con filtros aplicados |

Todos los endpoints aceptan parámetros: `estado`, `municipio`, `tipo_delito`, `anio_ini`, `anio_fin`, `anio`

---

## Notas
- Los datos se cargan en memoria al iniciar. Con los 7 ZIPs puede tardar 10-30 segundos en el primer arranque.
- Una vez cargados, todas las consultas son en memoria (rápidas).
- Probado en Chrome y Edge. Se recomienda Chrome para mejor rendimiento con datasets grandes.
