# ============================================================
# STAGE 1: imagen base con uv ya instalado
# ============================================================
# Esta línea "copia" el binario de uv desde la imagen oficial que
# publica el equipo de Astral (los creadores de uv), en vez de tener
# que instalarlo nosotros con pip o un script de instalación.
# Es más rápido y más confiable que instalar uv "a mano".
FROM ghcr.io/astral-sh/uv:0.5 AS uv

# ============================================================
# STAGE 2: nuestra imagen de aplicación
# ============================================================
# Partimos de Python 3.11 en su variante "slim": liviana pero
# compatible con librerías que tienen partes compiladas en C
# (pyarrow, numpy). Coincide con la versión que usás localmente.
FROM python:3.11-slim

# Copiamos el binario de uv desde el primer stage hacia esta imagen.
# /uv es donde vive el ejecutable dentro de la imagen oficial de uv;
# lo copiamos a /usr/local/bin para que quede disponible como comando.
COPY --from=uv /uv /usr/local/bin/uv

# WORKDIR define la carpeta de trabajo DENTRO del contenedor.
# Todas las instrucciones siguientes (COPY, RUN) se ejecutan
# relativas a esta carpeta. Es como hacer "cd /app" una sola vez
# y que todo lo demás ya esté parado ahí.
WORKDIR /app

# Copiamos SOLO los archivos de definición de dependencias primero,
# no todo el código todavía. Esto es una optimización importante
COPY pyproject.toml uv.lock ./

# Instalamos las dependencias usando uv.
# --frozen: usa exactamente las versiones que están en uv.lock,
#           sin intentar resolver versiones nuevas (reproducibilidad exacta)
# --no-dev: NO instala las dependencias de desarrollo (pytest), porque
#           el contenedor de producción no necesita correr tests,
#           solo necesita correr el pipeline -- imagen más liviana
RUN uv sync --frozen --no-dev

# Ahora sí copiamos el resto del código del proyecto.
COPY data_generator/ ./data_generator/
COPY pipeline/ ./pipeline/

# CMD define el comando que se ejecuta cuando el contenedor arranca.
# Usamos la misma forma que probamos localmente: "uv run python -m pipeline.run_pipeline"
# La sintaxis de lista (corchetes) es la forma recomendada ("exec form"),
# evita problemas con cómo se interpretan espacios y comillas.
CMD ["uv", "run", "python", "-m", "pipeline.run_pipeline"]