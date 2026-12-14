# Dashboard de Ejecución Presupuestal 2026 — INMP

Proyecto web estático conectado a **Consulta Amigable del Ministerio de Economía y Finanzas (MEF)** para la ruta:

`TOTAL → Gobierno Nacional (E) → Sector 11 Salud → Pliego 011 Ministerio de Salud → UE 011-127 Instituto Nacional Materno Perinatal`

El dashboard presenta información agregada por:

- Categoría Presupuestal.
- Producto / Proyecto.
- Función.
- Fuente de Financiamiento.
- Rubro.
- Genérica de Gasto.

## Cómo funciona la actualización

La página no intenta descargar el archivo nacional del MEF desde el navegador. Ese archivo es demasiado grande y la política CORS del MEF puede bloquear una página estática.

La solución incluida trabaja así:

1. GitHub Actions ejecuta `scripts/actualizar_mef.py` dos veces al día.
2. El programa consulta directamente las seis vistas agregadas de Consulta Amigable.
3. Verifica que las seis dimensiones cuadren en PIA, PIM, Certificación, Compromiso, Devengado y Girado.
4. Guarda una copia ligera en `data/mef-inmp-2026.json`.
5. GitHub Pages vuelve a publicar el repositorio.
6. `index.html` carga automáticamente el JSON cada vez que se abre el dashboard.

No se usan contraseñas, tokens escritos en el código, proxys CORS públicos ni bases de datos de terceros.

## Probarlo en la computadora

No abras `index.html` con doble clic, porque algunos navegadores impiden que una página `file://` lea un JSON local. Usa un servidor local.

### Opción A: Visual Studio Code

1. Abre esta carpeta en Visual Studio Code.
2. Instala la extensión **Live Server**, si todavía no la tienes.
3. Haz clic derecho sobre `index.html`.
4. Selecciona **Open with Live Server**.
5. El dashboard se abrirá normalmente y leerá `data/mef-inmp-2026.json`.

### Opción B: Python

Abre una terminal dentro de esta carpeta y ejecuta:

```bash
python -m http.server 8000
```

Luego abre [http://localhost:8000](http://localhost:8000).

## Publicarlo como proyecto nuevo en GitHub Pages

1. En GitHub crea un repositorio público nuevo, por ejemplo `dashboard-ejecucion-presupuestal-inmp-2026`.
2. Sube **todo el contenido de esta carpeta**, incluyendo `.github`, `data` y `scripts`.
3. En el repositorio entra a **Settings → Pages**.
4. En **Build and deployment**, selecciona **Deploy from a branch**.
5. Selecciona la rama `main`, la carpeta `/ (root)` y pulsa **Save**.
6. Entra a **Settings → Actions → General**.
7. En **Workflow permissions**, selecciona **Read and write permissions** y guarda el cambio. Esto permite que la tarea automática actualice únicamente el JSON del repositorio.
8. Entra a **Actions → Actualizar datos MEF del INMP → Run workflow** para ejecutar la primera actualización manual.
9. Espera a que el flujo termine con un indicador verde. GitHub Pages publicará el cambio automáticamente.

La dirección tendrá esta forma:

`https://TU-USUARIO.github.io/dashboard-ejecucion-presupuestal-inmp-2026/`

## Archivos principales

| Archivo | Función |
| --- | --- |
| `index.html` | Interfaz del dashboard y carga automática del JSON. |
| `data/mef-inmp-2026.json` | Copia ligera de las seis dimensiones del MEF. |
| `scripts/actualizar_mef.py` | Consulta, analiza y valida los datos oficiales. |
| `.github/workflows/actualizar-mef.yml` | Programa la actualización a las 09:15 y 17:15 de Lima. |

## Actualización manual desde una terminal

Con conexión a Internet y Python 3.10 o superior:

```bash
python scripts/actualizar_mef.py
```

El programa no reemplaza el JSON si la consulta falla o si las seis dimensiones no cuadran.

## Diagnóstico rápido

- **El dashboard conserva los datos anteriores:** revisa la pestaña **Actions** del repositorio.
- **El flujo aparece en rojo:** abre la ejecución y revisa el paso “Consultar las seis dimensiones oficiales del MEF”. El servidor del MEF puede estar temporalmente ocupado; ejecuta **Run workflow** más tarde.
- **La página funciona, pero el botón de recarga muestra un error:** confirma que se publicó la carpeta `data` y que el nombre sea exactamente `mef-inmp-2026.json`.
- **Al abrir por doble clic no se actualiza:** usa Live Server, `python -m http.server 8000` o GitHub Pages.

## Fuente oficial

- [Consulta Amigable — MEF](https://apps5.mineco.gob.pe/transparencia/Navegador/default.aspx?y=2026&ap=ActProy)

Los montos se muestran en soles. El avance corresponde a Devengado / PIM, según la definición presentada por Consulta Amigable.
