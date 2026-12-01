# Para Yohan: piloto de citas y prueba con GPU alquilada

Estado: pendiente de ejecutar por Yohan. Nada de lo de abajo se ha lanzado todavía.
Requisitos cubiertos: REQ-085 (piloto de citas) y REQ-094 (prueba con GPU alquilada).

Convención de rutas: `~` es tu carpeta de usuario; `<repo>` es el checkout de local-delegate; `<carpeta-bench>` es una carpeta de trabajo fuera del repo.

## 1. Piloto de citas (REQ-085)

**Qué mide:** si la variante «con citas» (`v1`) ayuda frente a la variante sin citas (`v0`) a la hora de delegar. Usa `scripts/adoption_experiment.py` con `--citations`, que fija las variantes a `v0,v1`.

### Paso 1: ver el coste estimado (sin gastar cuota)

```powershell
cd <repo>
.\.venv\Scripts\python.exe scripts\adoption_experiment.py --citations --dry-run --bench <carpeta-bench>
```

El `--dry-run` muestra el coste estimado y sale sin lanzar nada ni gastar cuota. Apunta el número que imprime (tareas × repeticiones × variantes, y la cuota estimada por corrida). Si el número te parece alto para tu cuota de hoy, para aquí.

### Paso 2: corrida real

Solo después de revisar el `--dry-run`:

```powershell
.\.venv\Scripts\python.exe scripts\adoption_experiment.py --citations --bench <carpeta-bench>
```

Sin `--yes` el script pregunta antes de gastar cuota; contesta a mano. Usa `--resume` si se corta a la mitad en vez de empezar de nuevo.

### Cuota que gasta

- Según el `--dry-run`: la cifra exacta sale de ese paso. No hay una cifra fija en esta entrada; se copia la que imprima el script.
- Coste en tiempo: depende de la cuota que imprima el `--dry-run`.

### Qué mirar en el resultado

- El veredicto que imprime el script al final (o recalculado con `--report-only <results.jsonl>`).
- Que las dos variantes tengan el mismo número de repeticiones. Si no, la comparación no vale.
- Que el veredicto no diga «no concluyente». Un «no concluyente» no es éxito (ver la nota de la ventana de P-4 en la memoria del proyecto).

### Cuándo darlo por bueno

- Se da por bueno solo si el veredicto favorece `v1` con margen claro en las tareas, y las dos variantes completaron todas las repeticiones.
- Si sale empate o «no concluyente», se anota así y no se vende como mejora.

## 2. Prueba con GPU alquilada (REQ-094)

**Qué prueba:** si un backend alquilado en la nube responde con la latencia, el arranque en frío y el coste que fijamos de antemano, frente a usar la API de pago.

### Elegir proveedor y GPU

- Proveedor: elige uno que ofrezca instancias por hora con GPU y que tenga cuenta de facturación accesible desde Uruguay (ver la nota de residencia del usuario).
- Tipo de GPU: elige según el perfil de VRAM que propone `local-delegate setup --detect` (8, 12, 16, 24 o 48 GB). No hay una marca recomendada aquí.
- Precio por hora: **<PRECIO-POR-HORA-GPU>**. Consúltalo en la página del proveedor el día que lo alquiles; no se copia ninguna cifra de esta entrada.

### Paso 1: arrancar el servidor en la GPU

En la instancia alquilada, con el repo instalado:

```bash
local-delegate setup --serve --tls tailscale
```

Opciones: `--tls tailscale` (por defecto; solo dentro de tu tailnet) o `--tls caddy --domain <dominio>` (público, con dominio propio). `setup --serve` genera `serve.sh` (Docker + systemd + clave en fichero con permisos 0600) y `cloud-init.yaml`. Usa `--dry-run` primero si quieres ver los pasos sin escribir nada.

Guarda la clave que genera el servidor en un lugar seguro. No la pegues en ningún chat.

### Paso 2: emparejar desde tu PC

Define la clave en una variable de entorno de tu sesión, sin escribirla en el comando:

```powershell
$sec = Read-Host -AsSecureString "Clave"
$env:<NOMBRE_VARIABLE_CLAVE> = [System.Net.NetworkCredential]::new('', $sec).Password
Remove-Variable sec
```

Luego, con la URL del servidor (`https://<host>:<puerto>`):

```powershell
local-delegate setup --join https://<host>:<puerto> --key-env <NOMBRE_VARIABLE_CLAVE>
```

`setup --join` comprueba la clave por https, la guarda en el almacén del sistema atada a ese host y ejecuta `install --base-url`. Si no defines la variable, el programa la pide por teclado.

### Paso 3: medir con el script de la PoC

```powershell
.\.venv\Scripts\python.exe scripts\remote_gpu_poc.py `
  --base-url https://<host>:<puerto>/v1 `
  --model <modelo> `
  --api-key-env <NOMBRE_VARIABLE_CLAVE> `
  --gpu-price-per-hour <PRECIO-POR-HORA-GPU> `
  --api-price-in <USD-por-millon-tokens-entrada> `
  --api-price-out <USD-por-millon-tokens-salida>
```

- `--gpu-price-per-hour`: el precio por hora que consultaste en el paso anterior.
- `--api-price-in` y `--api-price-out`: los precios de la API de pago que vas a comparar, en USD por millón de tokens. Sácalos de la página de precios del proveedor; no se usan cifras de memoria.
- `--requests`, `--max-tokens`, `--timeout` y `--ready-timeout` son opcionales; los valores por defecto ya están pensados para una prueba corta.
- El script mide un backend que ya levantaste. No alquila ni paga nada.

### Cómo leer el veredicto

- El script imprime latencia, arranque en frío y el coste de una semana según `--hours-per-day` y `--requests-per-day`.
- Se compara con el criterio fijado de antemano (umbrales fijos en el script). Un veredicto «no concluyente» no cuenta como éxito; repite la medición o amplía el número de peticiones.
- Solo se da por buena la GPU si cumple los umbrales y el coste semanal queda por debajo de la API de pago con los precios que pusiste.

### Paso 4: apagar la instancia al terminar

Apaga o destruye la instancia alquilada al terminar la medición. Cuando la dejas encendida, sigues pagando por hora aunque no la uses. Confirma en el panel del proveedor que el estado es «apagada» o «eliminada».

### Coste estimado

- Coste de la prueba: horas encendidas × precio por hora. Horas típicas de una prueba corta: **<HORAS-PRUEBA>** (incluye el arranque). Coste: **<HORAS-PRUEBA> × <PRECIO-POR-HORA-GPU> = <COSTE-PRUEBA>**.
- Si la dejas encendida una semana por error: 168 h × <PRECIO-POR-HORA-GPU>. Por eso el paso 4 no es opcional.
- Coste del piloto de citas: solo cuota de la suscripción (ver el `--dry-run`), sin gasto en la nube.

## Lanzamiento: lo que queda por decidir de los borradores (T31, 2026-11-30)

Los textos están en `docs/launch/` del repo; nada se ha enviado ni publicado.

- **Icono del plugin:** resuelto el 2026-11-30: el favicon del panel (`docs/launch/icon/`, SVG y PNG de 400 × 400).
- **Precios de servicios y del plan de Polar:** resuelto el 2026-11-30: 1.500–5.000 USD por paquete según alcance; Polar en dos niveles, 5 y 10 USD al mes.
- **Canal de contacto:** resuelto el 2026-11-30: GitHub Discussions (ya activado en el repo). Categoría «Services» creada por Yohan el 2026-11-30 (slug `services`, comprobada).
- **Idioma de la página de servicios:** resuelto el 2026-11-30: inglés y español (`servicios.en.md` y `servicios.md`).

## Tras publicar la 0.57.0 (2026-12-01)

Lo que queda y solo puedes hacer tú, en orden de utilidad:

1. **Panel en Claude Desktop (REQ-081).** Desde aquí no puedo manejar la ventana de Desktop. Abre una sesión
   de Claude Code dentro de Claude Desktop con el plugin `local-delegate` 0.57.0 (`/plugin` → actualizar si
   pide), haz una delegación cualquiera y mira que aparece el panel con la cola y las llamadas, en tema claro y
   oscuro. Si no aparece o se ve mal, dímelo con una captura y lo arreglo. Desbloquea: cerrar REQ-081.
2. **Show HN y Reddit.** Textos listos en `docs/launch/show-hn.md` y `docs/launch/reddit-localllama.md`.
   Mejor de martes a jueves, entre las 10:00 y las 12:00 de Uruguay (mañana en EE. UU.); uno por día, no los dos
   el mismo día.
3. **Formularios web de listas** (piden tu cuenta o un formulario; el texto de la entrada está en
   `docs/launch/awesome-prs.md`):
   - https://mcpservers.org/submit
   - el formulario de issues de `hesreallyhim/awesome-claude-code` («Recommend a resource»);
   - https://claude.ai/directory/manage (directorio de plugins de Claude Code).
4. **Marketplace de Cline.** Su formulario exige haber probado que Cline instala el servidor desde el README.
   Prueba en VS Code con Cline: «instala local-delegate desde https://github.com/ZahiriNatZuke/local-delegate».
   Si lo instala, abre el issue con el texto de `docs/launch/cline-marketplace.md` (el logo está en
   `docs/launch/icon/`).
5. **Mac.** Actualizar a la 0.57.0 (`local-delegate install --dry-run` primero) y los arreglos de
   `evidence/para-yohan-mac.md`.
6. **Más adelante (sin prisa):** alta en GitHub Sponsors y Polar cuando tengas las cuentas (textos en
   `docs/launch/github-sponsors-supporter.md`, `polar-plan.md` y `FUNDING.yml`); el piloto de citas y la prueba con
   GPU alquilada de las secciones 1 y 2.
